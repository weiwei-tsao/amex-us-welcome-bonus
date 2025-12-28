"""Network management for AmEx Welcome Bonus Monitor."""

import os
import re
import socket
import subprocess
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

from .logger import LoggerMixin


class InterfaceType(Enum):
    """Network interface types."""

    WIFI = "wifi"
    ETHERNET = "ethernet"
    HOTSPOT = "hotspot"
    VPN = "vpn"
    UNKNOWN = "unknown"


class RotationStrategy(Enum):
    """IP rotation strategies."""

    ROUND_ROBIN = "round_robin"
    RANDOM = "random"
    SEQUENTIAL = "sequential"


@dataclass
class NetworkInterface:
    """Represents a network interface."""

    name: str
    interface_id: str
    type: InterfaceType = InterfaceType.UNKNOWN
    enabled: bool = True
    last_ip: Optional[str] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "NetworkInterface":
        """Create from dictionary."""
        interface_type = data.get("type", "unknown")
        if isinstance(interface_type, str):
            try:
                interface_type = InterfaceType(interface_type)
            except ValueError:
                interface_type = InterfaceType.UNKNOWN

        return cls(
            name=data.get("name", "Unknown"),
            interface_id=data.get("interface_id", ""),
            type=interface_type,
            enabled=data.get("enabled", True),
            last_ip=data.get("last_ip"),
        )


@dataclass
class NetworkConfig:
    """Configuration for network management."""

    rotation_enabled: bool = False
    interfaces: List[NetworkInterface] = field(default_factory=list)
    rotation_strategy: RotationStrategy = RotationStrategy.ROUND_ROBIN
    dns_flush_enabled: bool = True
    ip_check_url: str = "https://api.ipify.org"
    ip_check_timeout: int = 10
    retry_count: int = 3
    retry_delay: float = 1.0

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "NetworkConfig":
        """Create from dictionary."""
        interfaces = []
        for iface_data in data.get("interfaces", []):
            interfaces.append(NetworkInterface.from_dict(iface_data))

        strategy = data.get("rotation_strategy", "round_robin")
        if isinstance(strategy, str):
            try:
                strategy = RotationStrategy(strategy)
            except ValueError:
                strategy = RotationStrategy.ROUND_ROBIN

        return cls(
            rotation_enabled=data.get("rotation_enabled", False),
            interfaces=interfaces,
            rotation_strategy=strategy,
            dns_flush_enabled=data.get("dns_flush_enabled", True),
            ip_check_url=data.get("ip_check_url", "https://api.ipify.org"),
            ip_check_timeout=data.get("ip_check_timeout", 10),
            retry_count=data.get("retry_count", 3),
            retry_delay=data.get("retry_delay", 1.0),
        )


@dataclass
class NetworkStatus:
    """Current network status."""

    connected: bool = False
    current_interface: Optional[str] = None
    current_ip: Optional[str] = None
    last_rotation: Optional[float] = None
    rotation_count: int = 0
    error_count: int = 0
    last_error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "connected": self.connected,
            "current_interface": self.current_interface,
            "current_ip": self.current_ip,
            "last_rotation": self.last_rotation,
            "rotation_count": self.rotation_count,
            "error_count": self.error_count,
            "last_error": self.last_error,
        }


class NetworkManager(LoggerMixin):
    """
    Manages network interfaces and IP rotation.

    Provides functionality for:
    - Network interface detection (macOS)
    - IP rotation (round-robin or random)
    - DNS cache flushing
    - IP change verification
    """

    def __init__(self, config: Optional[NetworkConfig] = None):
        """
        Initialize network manager.

        Args:
            config: Network configuration
        """
        self._config = config or NetworkConfig()
        self._status = NetworkStatus()
        self._current_interface_index = 0
        self._on_ip_change: Optional[Callable[[str, str], None]] = None
        self._on_error: Optional[Callable[[str], None]] = None

        # Detect available interfaces if none configured
        if self._config.rotation_enabled and not self._config.interfaces:
            self._detect_interfaces()

    @property
    def config(self) -> NetworkConfig:
        """Get configuration."""
        return self._config

    @property
    def status(self) -> NetworkStatus:
        """Get current status."""
        return self._status

    @property
    def interfaces(self) -> List[NetworkInterface]:
        """Get configured interfaces."""
        return self._config.interfaces

    @property
    def rotation_enabled(self) -> bool:
        """Check if rotation is enabled."""
        return self._config.rotation_enabled

    def on(self, event: str, callback: Callable) -> None:
        """Register event callback."""
        if event == "on_ip_change":
            self._on_ip_change = callback
        elif event == "on_error":
            self._on_error = callback

    def _detect_interfaces(self) -> None:
        """Detect available network interfaces on macOS."""
        try:
            # Get list of network services
            result = subprocess.run(
                ["networksetup", "-listallnetworkservices"],
                capture_output=True,
                text=True,
                timeout=10,
            )

            if result.returncode != 0:
                self.logger.warning("Failed to list network services")
                return

            lines = result.stdout.strip().split("\n")
            # Skip first line (header)
            for line in lines[1:]:
                if line.startswith("*"):
                    continue  # Disabled service

                interface_type = InterfaceType.UNKNOWN
                if "Wi-Fi" in line:
                    interface_type = InterfaceType.WIFI
                elif "Ethernet" in line:
                    interface_type = InterfaceType.ETHERNET
                elif "iPhone" in line or "Hotspot" in line:
                    interface_type = InterfaceType.HOTSPOT
                elif "VPN" in line:
                    interface_type = InterfaceType.VPN

                # Get interface ID
                interface_id = self._get_interface_id(line)
                if interface_id:
                    self._config.interfaces.append(
                        NetworkInterface(
                            name=line.strip(),
                            interface_id=interface_id,
                            type=interface_type,
                            enabled=True,
                        )
                    )

            self.logger.info(f"Detected {len(self._config.interfaces)} interfaces")

        except Exception as e:
            self.logger.error(f"Failed to detect interfaces: {e}")

    def _get_interface_id(self, service_name: str) -> Optional[str]:
        """Get the BSD interface ID for a service name."""
        try:
            result = subprocess.run(
                ["networksetup", "-listallhardwareports"],
                capture_output=True,
                text=True,
                timeout=10,
            )

            if result.returncode != 0:
                return None

            lines = result.stdout.split("\n")
            found_service = False

            for line in lines:
                if f"Hardware Port: {service_name}" in line:
                    found_service = True
                elif found_service and line.startswith("Device:"):
                    return line.split(":")[1].strip()
                elif found_service and line.startswith("Hardware Port:"):
                    break

            return None

        except Exception:
            return None

    def get_current_ip(self) -> Optional[str]:
        """
        Get current public IP address.

        Returns:
            Public IP address or None if unavailable
        """
        for attempt in range(self._config.retry_count):
            try:
                import urllib.request

                with urllib.request.urlopen(
                    self._config.ip_check_url,
                    timeout=self._config.ip_check_timeout,
                ) as response:
                    ip = response.read().decode("utf-8").strip()
                    self._status.current_ip = ip
                    self._status.connected = True
                    return ip

            except Exception as e:
                if attempt < self._config.retry_count - 1:
                    time.sleep(self._config.retry_delay)
                else:
                    self.logger.error(f"Failed to get IP: {e}")
                    self._status.last_error = str(e)
                    self._status.error_count += 1

        return None

    def get_interface_ip(self, interface_id: str) -> Optional[str]:
        """
        Get IP address for a specific interface.

        Args:
            interface_id: BSD interface ID (e.g., en0)

        Returns:
            IP address or None
        """
        try:
            result = subprocess.run(
                ["ipconfig", "getifaddr", interface_id],
                capture_output=True,
                text=True,
                timeout=5,
            )

            if result.returncode == 0:
                return result.stdout.strip()
            return None

        except Exception as e:
            self.logger.debug(f"Failed to get interface IP: {e}")
            return None

    def check_interface_available(self, interface: NetworkInterface) -> bool:
        """
        Check if an interface is available and has connectivity.

        Args:
            interface: Network interface to check

        Returns:
            True if available
        """
        if not interface.enabled:
            return False

        # Check if interface has an IP
        ip = self.get_interface_ip(interface.interface_id)
        if not ip:
            return False

        interface.last_ip = ip
        return True

    def get_available_interfaces(self) -> List[NetworkInterface]:
        """Get list of available interfaces with connectivity."""
        available = []
        for interface in self._config.interfaces:
            if self.check_interface_available(interface):
                available.append(interface)
        return available

    def flush_dns_cache(self) -> bool:
        """
        Flush DNS cache (macOS).

        Returns:
            True if successful
        """
        if not self._config.dns_flush_enabled:
            return True

        try:
            # macOS DNS cache flush
            result = subprocess.run(
                ["dscacheutil", "-flushcache"],
                capture_output=True,
                timeout=10,
            )

            if result.returncode == 0:
                self.logger.debug("DNS cache flushed")
                return True

            self.logger.warning("DNS flush command failed")
            return False

        except Exception as e:
            self.logger.error(f"Failed to flush DNS cache: {e}")
            return False

    def set_interface(self, interface: NetworkInterface) -> bool:
        """
        Set the active network interface.

        Args:
            interface: Interface to activate

        Returns:
            True if successful
        """
        try:
            # On macOS, we can try to set network order preference
            # or disable/enable interfaces. This is a simplified version.
            self._status.current_interface = interface.name
            self.logger.info(f"Set active interface: {interface.name}")
            return True

        except Exception as e:
            self.logger.error(f"Failed to set interface: {e}")
            return False

    def rotate_interface(self) -> bool:
        """
        Rotate to the next available network interface.

        Returns:
            True if rotation successful
        """
        if not self._config.rotation_enabled:
            self.logger.debug("Rotation is disabled")
            return False

        available = self.get_available_interfaces()
        if len(available) < 2:
            self.logger.warning("Not enough interfaces for rotation")
            return False

        old_ip = self.get_current_ip()

        # Get next interface based on strategy
        if self._config.rotation_strategy == RotationStrategy.ROUND_ROBIN:
            self._current_interface_index = (
                self._current_interface_index + 1
            ) % len(available)
            next_interface = available[self._current_interface_index]
        elif self._config.rotation_strategy == RotationStrategy.RANDOM:
            import random

            next_interface = random.choice(available)
        else:
            self._current_interface_index = (
                self._current_interface_index + 1
            ) % len(available)
            next_interface = available[self._current_interface_index]

        # Set the interface
        if not self.set_interface(next_interface):
            return False

        # Flush DNS cache
        self.flush_dns_cache()

        # Wait for new IP
        time.sleep(2)

        # Verify IP changed
        new_ip = self.get_current_ip()
        if new_ip and new_ip != old_ip:
            self._status.rotation_count += 1
            self._status.last_rotation = time.time()

            if self._on_ip_change:
                try:
                    self._on_ip_change(old_ip or "", new_ip)
                except Exception as e:
                    self.logger.error(f"IP change callback error: {e}")

            self.logger.info(f"IP rotated: {old_ip} -> {new_ip}")
            return True
        else:
            self.logger.warning("IP did not change after rotation")
            return False

    def verify_connectivity(self) -> bool:
        """
        Verify network connectivity.

        Returns:
            True if connected to internet
        """
        try:
            # Try to connect to Google DNS
            socket.create_connection(("8.8.8.8", 53), timeout=5)
            self._status.connected = True
            return True
        except OSError:
            self._status.connected = False
            return False

    def get_statistics(self) -> Dict[str, Any]:
        """Get network statistics."""
        return {
            "connected": self._status.connected,
            "current_ip": self._status.current_ip,
            "current_interface": self._status.current_interface,
            "rotation_count": self._status.rotation_count,
            "error_count": self._status.error_count,
            "available_interfaces": len(self.get_available_interfaces()),
            "total_interfaces": len(self._config.interfaces),
        }


def create_network_manager(config: Dict[str, Any]) -> NetworkManager:
    """
    Factory function to create NetworkManager from config dict.

    Args:
        config: Configuration dictionary

    Returns:
        Configured NetworkManager instance
    """
    network_config = config.get("network", {})
    return NetworkManager(NetworkConfig.from_dict(network_config))
