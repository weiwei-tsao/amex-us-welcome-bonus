import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time
import re

# --- Offer matching regex patterns ---
patterns = [
    r'Earn\s+(\d{2,3}(?:,\d{3})*)\s*Membership\s+Rewards',
    r'earn\s+(\d{2,3}(?:,\d{3})*)\s*Membership\s+Rewards',
    r'(\d{2,3}(?:,\d{3})*)\s*Membership\s+Rewards®?\s*Points',
    r'up\s+to\s+(\d{2,3}(?:,\d{3})*)\s*Membership\s+Rewards®?\s*points?\s+back',
    r'welcome\s+bonus\s+of\s+(\d{2,3}(?:,\d{3})*)',
    r'Welcome\s+Offer:\s*(\d{2,3}(?:,\d{3})*)',
    r'header--[^"]*">.*?(\d{2,3}(?:,\d{3})*)\s*Membership\s+Rewards',
    r'class="[^"]*">.*?(\d{2,3}(?:,\d{3})*)\s*Membership\s+Rewards',
]

# --- Static test function ---
def test_patterns_on_file():
    print("\n--- Testing patterns on debug_page.html ---")
    try:
        with open('debug_page.html', 'r', encoding='utf-8') as f:
            content = f.read()

        offers = []
        for pattern in patterns:
            print(f"\nTrying pattern: {pattern}")
            matches = re.finditer(pattern, content, re.IGNORECASE | re.DOTALL)
            for match in matches:
                try:
                    full_text = match.group(0)
                    value_str = match.group(1)
                    print(f"Found text: '{full_text}'")
                    print(f"Extracted value: '{value_str}'")

                    clean_value = re.sub(r'[^\d,]', '', value_str)
                    value = float(clean_value.replace(',', ''))

                    if value >= 10000:
                        offers.append(value)
                        print(f"Added offer: {value:,.0f} points")
                except Exception as e:
                    print(f"Error processing match: {e}")
                    continue

        if offers:
            print("\nAll found offers:", [int(x) for x in offers])
            print(f"Highest offer: {max(offers):,.0f} points")
        else:
            print("\nNo offers found in debug file!")
            print("\nContent sample:")
            print(content[:500])

    except FileNotFoundError:
        print("debug_page.html not found!")
    except Exception as e:
        print(f"Error testing patterns: {e}")

# --- Visual alert ---
def play_alert():
    print('\a')
    print("\n" + "!" * 50)
    print("HIGH OFFER FOUND!")
    print("!" * 50 + "\n")

# --- Main check loop using stealth browser ---
def check_for_offer():
    while True:
        try:
            print("\n=== Launching new Chrome session ===")
            options = uc.ChromeOptions()
            options.add_argument("--start-maximized")
            driver = uc.Chrome(options=options)

            print("Navigating to AmEx offer page...")
            driver.get("https://www.americanexpress.com/us/credit-cards/business/business-credit-cards/american-express-business-platinum-credit-card-amex/")
            
            WebDriverWait(driver, 30).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )

            print("Scrolling to load content...")
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight/2);")
            time.sleep(5)
            driver.execute_script("window.scrollTo(0, 0);")
            time.sleep(5)

            page_content = driver.page_source
            offers = []

            for pattern in patterns:
                matches = re.finditer(pattern, page_content, re.IGNORECASE | re.DOTALL)
                for match in matches:
                    try:
                        value_str = match.group(1)
                        clean_value = re.sub(r'[^\d,]', '', value_str)
                        value = float(clean_value.replace(',', ''))
                        if value >= 10000:
                            offers.append(value)
                            print(f"Found offer: {value:,.0f} points")
                    except Exception:
                        continue

            if not offers:
                print("No point offers found.")
            else:
                max_offer = max(offers)
                print(f"\nFound offers: {[int(x) for x in offers]}")
                print(f"Current highest offer: {max_offer:,.0f} points")

                if max_offer >= 250000:
                    print("🎯 Found 250k offer! Keeping browser open.")
                    print("URL:", driver.current_url)
                    input("Press Enter to close the browser and exit...")
                    driver.quit()
                    break
                elif max_offer >= 200000:
                    print(f"⭐ Found {int(max_offer):,} offer. Checking again in 1 minute...")

            driver.quit()

            # Sleep based on result
            if offers and max(offers) >= 200000:
                time.sleep(60)  # 1 minute
            else:
                print("Sleeping 5 seconds before next check...")
                time.sleep(5)

        except KeyboardInterrupt:
            print("\nInterrupted by user. Exiting...")
            break
        except Exception as e:
            print(f"\n❌ Error: {e}")
            if 'driver' in locals():
                try:
                    driver.quit()
                except:
                    pass
            print("Retrying in 60 seconds...")
            time.sleep(60)


# --- Main entry ---
if __name__ == "__main__":
    test_patterns_on_file()
    response = input("\nContinue with live checking? (y/n): ")
    if response.lower() == 'y':
        check_for_offer()