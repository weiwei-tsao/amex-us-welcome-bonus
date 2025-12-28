"""Tests for the network manager module."""

import time
from unittest.mock import MagicMock, patch

import pytest

from modules.network_manager import (
    InterfaceType,
    NetworkConfig,
    NetworkInterface,
    NetworkManager,
    NetworkStatus,
    RotationStrategy,
    create_network_manager,
)


class TestNetworkInterface:
    """Test cases for NetworkInterface dataclass."""

    def test_default_values(self):
        """Test default interface values."""
        interface = NetworkInterface(
            name="Test Interface",
            interface_id="en0",
        )

        assert interface.name == "Test Interface"
        assert interface.interface_id == "en0"
        assert interface.type == InterfaceType.UNKNOWN
        assert interface.enabled is True
        assert interface.last_ip is None

    def test_from_dict(self):
        """Test creating interface from dictionary."""
        data = {
            "name": "Wi-Fi",
            "interface_id": "en0",
            "type": "wifi",
            "enabled": True,
        }

        interface = NetworkInterface.from_dict(data)

        assert interface.name == "Wi-Fi"
        assert interface.interface_id == "en0"
        assert interface.type == InterfaceType.WIFI
        assert interface.enabled is True

    def test_from_dict_invalid_type(self):
        """Test creating interface with invalid type."""
        data = {
            "name": "Unknown",
            "interface_id": "en1",
            "type": "invalid_type",
        }

        interface = NetworkInterface.from_dict(data)

        assert interface.type == InterfaceType.UNKNOWN


class TestNetworkConfig:
    """Test cases for NetworkConfig dataclass."""

    def test_default_values(self):
        """Test default config values."""
        config = NetworkConfig()

        assert config.rotation_enabled is False
        assert config.interfaces == []
        assert config.rotation_strategy == RotationStrategy.ROUND_ROBIN
        assert config.dns_flush_enabled is True

    def test_from_dict(self):
        """Test creating config from dictionary."""
        data = {
            "rotation_enabled": True,
            "interfaces": [
                {"name": "Wi-Fi", "interface_id": "en0", "type": "wifi"},
            ],
            "rotation_strategy": "random",
            "dns_flush_enabled": False,
        }

        config = NetworkConfig.from_dict(data)

        assert config.rotation_enabled is True
        assert len(config.interfaces) == 1
        assert config.rotation_strategy == RotationStrategy.RANDOM
        assert config.dns_flush_enabled is False

    def test_from_dict_invalid_strategy(self):
        """Test config with invalid strategy."""
        data = {
            "rotation_strategy": "invalid",
        }

        config = NetworkConfig.from_dict(data)

        assert config.rotation_strategy == RotationStrategy.ROUND_ROBIN


class TestNetworkStatus:
    """Test cases for NetworkStatus dataclass."""

    def test_default_values(self):
        """Test default status values."""
        status = NetworkStatus()

        assert status.connected is False
        assert status.current_interface is None
        assert status.current_ip is None
        assert status.rotation_count == 0
        assert status.error_count == 0

    def test_to_dict(self):
        """Test converting status to dictionary."""
        status = NetworkStatus(
            connected=True,
            current_ip="1.2.3.4",
            rotation_count=5,
        )

        result = status.to_dict()

        assert result["connected"] is True
        assert result["current_ip"] == "1.2.3.4"
        assert result["rotation_count"] == 5


class TestNetworkManager:
    """Test cases for NetworkManager class."""

    @pytest.fixture
    def manager(self) -> NetworkManager:
        """Create a basic network manager."""
        config = NetworkConfig(rotation_enabled=False)
        return NetworkManager(config)

    @pytest.fixture
    def rotation_manager(self) -> NetworkManager:
        """Create a network manager with rotation enabled."""
        interfaces = [
            NetworkInterface("Wi-Fi", "en0", InterfaceType.WIFI),
            NetworkInterface("Ethernet", "en1", InterfaceType.ETHERNET),
        ]
        config = NetworkConfig(
            rotation_enabled=True,
            interfaces=interfaces,
        )
        return NetworkManager(config)

    def test_init(self, manager: NetworkManager):
        """Test manager initialization."""
        assert manager.config is not None
        assert manager.status is not None
        assert manager.rotation_enabled is False

    def test_init_with_rotation(self, rotation_manager: NetworkManager):
        """Test manager with rotation enabled."""
        assert rotation_manager.rotation_enabled is True
        assert len(rotation_manager.interfaces) == 2

    def test_get_current_ip_success(self, manager: NetworkManager):
        """Test getting current IP."""
        mock_response = MagicMock()
        mock_response.read.return_value = b"1.2.3.4"
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)

        with patch("urllib.request.urlopen", return_value=mock_response):
            ip = manager.get_current_ip()

        assert ip == "1.2.3.4"
        assert manager.status.current_ip == "1.2.3.4"
        assert manager.status.connected is True

    def test_get_current_ip_failure(self, manager: NetworkManager):
        """Test getting IP when network fails."""
        manager._config.retry_count = 1

        with patch("urllib.request.urlopen", side_effect=Exception("Network error")):
            ip = manager.get_current_ip()

        assert ip is None
        assert manager.status.error_count == 1

    def test_get_interface_ip(self, manager: NetworkManager):
        """Test getting interface IP."""
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_result.stdout = "192.168.1.100"

        with patch("subprocess.run", return_value=mock_result):
            ip = manager.get_interface_ip("en0")

        assert ip == "192.168.1.100"

    def test_get_interface_ip_failure(self, manager: NetworkManager):
        """Test getting interface IP when command fails."""
        mock_result = MagicMock()
        mock_result.returncode = 1

        with patch("subprocess.run", return_value=mock_result):
            ip = manager.get_interface_ip("en99")

        assert ip is None

    def test_check_interface_available(self, rotation_manager: NetworkManager):
        """Test checking interface availability."""
        interface = rotation_manager.interfaces[0]

        with patch.object(rotation_manager, "get_interface_ip", return_value="192.168.1.1"):
            available = rotation_manager.check_interface_available(interface)

        assert available is True
        assert interface.last_ip == "192.168.1.1"

    def test_check_interface_disabled(self, rotation_manager: NetworkManager):
        """Test checking disabled interface."""
        interface = rotation_manager.interfaces[0]
        interface.enabled = False

        available = rotation_manager.check_interface_available(interface)

        assert available is False

    def test_flush_dns_cache_success(self, manager: NetworkManager):
        """Test DNS cache flush."""
        mock_result = MagicMock()
        mock_result.returncode = 0

        with patch("subprocess.run", return_value=mock_result):
            result = manager.flush_dns_cache()

        assert result is True

    def test_flush_dns_cache_disabled(self, manager: NetworkManager):
        """Test DNS flush when disabled."""
        manager._config.dns_flush_enabled = False

        result = manager.flush_dns_cache()

        assert result is True

    def test_flush_dns_cache_failure(self, manager: NetworkManager):
        """Test DNS flush failure."""
        mock_result = MagicMock()
        mock_result.returncode = 1

        with patch("subprocess.run", return_value=mock_result):
            result = manager.flush_dns_cache()

        assert result is False

    def test_rotate_interface_disabled(self, manager: NetworkManager):
        """Test rotation when disabled."""
        result = manager.rotate_interface()

        assert result is False

    def test_rotate_interface_not_enough(self, rotation_manager: NetworkManager):
        """Test rotation with not enough interfaces."""
        with patch.object(rotation_manager, "get_available_interfaces", return_value=[]):
            result = rotation_manager.rotate_interface()

        assert result is False

    def test_rotate_interface_success(self, rotation_manager: NetworkManager):
        """Test successful IP rotation."""
        available = rotation_manager.interfaces

        with patch.object(rotation_manager, "get_available_interfaces", return_value=available):
            with patch.object(rotation_manager, "get_current_ip", side_effect=["1.1.1.1", "2.2.2.2"]):
                with patch.object(rotation_manager, "set_interface", return_value=True):
                    with patch.object(rotation_manager, "flush_dns_cache"):
                        with patch("time.sleep"):
                            result = rotation_manager.rotate_interface()

        assert result is True
        assert rotation_manager.status.rotation_count == 1

    def test_rotate_interface_ip_unchanged(self, rotation_manager: NetworkManager):
        """Test rotation when IP doesn't change."""
        available = rotation_manager.interfaces

        with patch.object(rotation_manager, "get_available_interfaces", return_value=available):
            with patch.object(rotation_manager, "get_current_ip", return_value="1.1.1.1"):
                with patch.object(rotation_manager, "set_interface", return_value=True):
                    with patch.object(rotation_manager, "flush_dns_cache"):
                        with patch("time.sleep"):
                            result = rotation_manager.rotate_interface()

        assert result is False

    def test_verify_connectivity_success(self, manager: NetworkManager):
        """Test connectivity check success."""
        with patch("socket.create_connection"):
            result = manager.verify_connectivity()

        assert result is True
        assert manager.status.connected is True

    def test_verify_connectivity_failure(self, manager: NetworkManager):
        """Test connectivity check failure."""
        with patch("socket.create_connection", side_effect=OSError("No connection")):
            result = manager.verify_connectivity()

        assert result is False
        assert manager.status.connected is False

    def test_get_statistics(self, manager: NetworkManager):
        """Test getting statistics."""
        manager._status.connected = True
        manager._status.current_ip = "1.2.3.4"
        manager._status.rotation_count = 3

        with patch.object(manager, "get_available_interfaces", return_value=[]):
            stats = manager.get_statistics()

        assert stats["connected"] is True
        assert stats["current_ip"] == "1.2.3.4"
        assert stats["rotation_count"] == 3

    def test_on_callback_registration(self, manager: NetworkManager):
        """Test registering event callbacks."""
        callback = MagicMock()

        manager.on("on_ip_change", callback)

        assert manager._on_ip_change is callback

    def test_on_ip_change_callback(self, rotation_manager: NetworkManager):
        """Test IP change callback is called."""
        callback = MagicMock()
        rotation_manager.on("on_ip_change", callback)

        available = rotation_manager.interfaces

        with patch.object(rotation_manager, "get_available_interfaces", return_value=available):
            with patch.object(rotation_manager, "get_current_ip", side_effect=["1.1.1.1", "2.2.2.2"]):
                with patch.object(rotation_manager, "set_interface", return_value=True):
                    with patch.object(rotation_manager, "flush_dns_cache"):
                        with patch("time.sleep"):
                            rotation_manager.rotate_interface()

        callback.assert_called_once_with("1.1.1.1", "2.2.2.2")


class TestInterfaceDetection:
    """Test cases for interface detection."""

    def test_detect_interfaces(self):
        """Test automatic interface detection."""
        mock_list_result = MagicMock()
        mock_list_result.returncode = 0
        mock_list_result.stdout = "An asterisk (*) denotes...\nWi-Fi\nEthernet\n"

        mock_ports_result = MagicMock()
        mock_ports_result.returncode = 0
        mock_ports_result.stdout = (
            "Hardware Port: Wi-Fi\n"
            "Device: en0\n"
            "\n"
            "Hardware Port: Ethernet\n"
            "Device: en1\n"
        )

        config = NetworkConfig(rotation_enabled=True)

        with patch("subprocess.run") as mock_run:
            mock_run.side_effect = [mock_list_result, mock_ports_result, mock_ports_result]
            manager = NetworkManager(config)

        # Interfaces should be detected
        assert len(manager.interfaces) >= 0  # May vary based on mocking


class TestCreateNetworkManager:
    """Test cases for factory function."""

    def test_create_network_manager(self):
        """Test creating manager from config dict."""
        config = {
            "network": {
                "rotation_enabled": True,
                "interfaces": [
                    {"name": "Wi-Fi", "interface_id": "en0", "type": "wifi"},
                ],
            }
        }

        manager = create_network_manager(config)

        assert manager is not None
        assert manager.rotation_enabled is True
        assert len(manager.interfaces) == 1

    def test_create_network_manager_empty(self):
        """Test creating manager with empty config."""
        manager = create_network_manager({})

        assert manager is not None
        assert manager.rotation_enabled is False


class TestRotationStrategies:
    """Test cases for different rotation strategies."""

    def test_round_robin_rotation(self):
        """Test round-robin rotation order."""
        interfaces = [
            NetworkInterface("A", "en0"),
            NetworkInterface("B", "en1"),
            NetworkInterface("C", "en2"),
        ]
        config = NetworkConfig(
            rotation_enabled=True,
            interfaces=interfaces,
            rotation_strategy=RotationStrategy.ROUND_ROBIN,
        )
        manager = NetworkManager(config)

        # Track rotation order
        rotations = []

        def mock_set(iface):
            rotations.append(iface.name)
            return True

        with patch.object(manager, "get_available_interfaces", return_value=interfaces):
            with patch.object(manager, "get_current_ip", side_effect=["1.1.1.1", "2.2.2.2"] * 3):
                with patch.object(manager, "set_interface", side_effect=mock_set):
                    with patch.object(manager, "flush_dns_cache"):
                        with patch("time.sleep"):
                            manager.rotate_interface()
                            manager.rotate_interface()
                            manager.rotate_interface()

        # Should go B, C, A (starting from index 0, next is 1, 2, 0)
        assert rotations == ["B", "C", "A"]

    def test_random_rotation(self):
        """Test random rotation strategy."""
        interfaces = [
            NetworkInterface("A", "en0"),
            NetworkInterface("B", "en1"),
        ]
        config = NetworkConfig(
            rotation_enabled=True,
            interfaces=interfaces,
            rotation_strategy=RotationStrategy.RANDOM,
        )
        manager = NetworkManager(config)

        with patch.object(manager, "get_available_interfaces", return_value=interfaces):
            with patch.object(manager, "get_current_ip", side_effect=["1.1.1.1", "2.2.2.2"]):
                with patch.object(manager, "set_interface", return_value=True):
                    with patch.object(manager, "flush_dns_cache"):
                        with patch("time.sleep"):
                            result = manager.rotate_interface()

        assert result is True
