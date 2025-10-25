import requests
from bs4 import BeautifulSoup
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
import sys

# Lock for thread-safe printing
print_lock = threading.Lock()

def get_all_sitemap_urls(sitemap_url, visited=None):
    """Recursively fetch all page URLs from a sitemap or sitemap index."""
    if visited is None:
        visited = set()

    urls = []
    try:
        response = requests.get(sitemap_url, timeout=105)
        response.raise_for_status()
    except Exception as e:
        print(f"⚠️ Failed to fetch {sitemap_url}: {e}")
        return urls

    try:
        root = ET.fromstring(response.text)
    except ET.ParseError as e:
        print(f"⚠️ Failed to parse XML from {sitemap_url}: {e}")
        return urls

    namespace = {'ns': 'http://www.sitemaps.org/schemas/sitemap/0.9'}

    # If sitemap index → recurse
    if root.tag.endswith('sitemapindex'):
        sitemap_locs = [elem.text for elem in root.findall('.//ns:loc', namespace)]
        for sm_url in sitemap_locs:
            if sm_url not in visited:
                visited.add(sm_url)
                print(f"🔁 Found child sitemap: {sm_url}")
                urls.extend(get_all_sitemap_urls(sm_url, visited))
    else:
        # Normal sitemap → extract URLs
        page_urls = [elem.text for elem in root.findall('.//ns:loc', namespace)]
        print(f"📄 Found {len(page_urls)} URLs in {sitemap_url}")
        urls.extend(page_urls)

    return urls


def check_page_for_target(page_url, target_url):
    """Check a single page for target URL."""
    try:
        res = requests.get(page_url, timeout=100)
        if res.status_code == 200:
            soup = BeautifulSoup(res.text, "html.parser")
            for link in soup.find_all("a", href=True):
                if target_url in link["href"]:
                    with print_lock:
                        print(f"✅ Found in: {page_url}")
                    return page_url
    except Exception as e:
        with print_lock:
            print(f"⚠️ Error processing {page_url}: {e}")
    return None


def find_target_in_pages(sitemap_url, target_url, max_threads=10):
    """Return list of pages containing the target URL (multi-threaded) with progress tracking."""
    all_urls = get_all_sitemap_urls(sitemap_url)
    total = len(all_urls)
    found_in = []

    if total == 0:
        print("❌ No URLs found in the sitemap.")
        return found_in

    print(f"\n🔍 Checking {total} pages for target URL: {target_url}\n")

    processed = 0
    progress_lock = threading.Lock()

    def task(url):
        nonlocal processed
        result = check_page_for_target(url, target_url)
        with progress_lock:
            processed += 1
            percent = (processed / total) * 100
            sys.stdout.write(f"\r📊 Progress: {processed}/{total} URLs processed ({percent:.1f}%)")
            sys.stdout.flush()
        return result

    with ThreadPoolExecutor(max_workers=max_threads) as executor:
        futures = [executor.submit(task, url) for url in all_urls]
        for future in as_completed(futures):
            result = future.result()
            if result:
                found_in.append(result)

    print("\n✅ Scanning complete.")
    return found_in


if __name__ == "__main__":
    sitemap_url = input("Enter sitemap URL: ").strip()
    target_url = input("Enter target URL to search for: ").strip()

    result = find_target_in_pages(sitemap_url, target_url, max_threads=20)

    if result:
        print("\n📄 Pages containing the target URL:")
        for url in result:
            print(url)

        # Save to results.txt
        with open("results.txt", "w", encoding="utf-8") as f:
            for url in result:
                f.write(url + "\n")
        print(f"\n💾 Results saved to results.txt ({len(result)} URLs found).")
    else:
        print("\n❌ No pages found containing the target URL.")
