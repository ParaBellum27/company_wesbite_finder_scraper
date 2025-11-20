#!/usr/bin/env python3
"""
M&A Firm Email Finder - Simple List Version
For CSV files with just company names (no websites)

Installation:
    pip install requests beautifulsoup4 lxml

Usage:
    python scraper.py --input m_a_george_list_-_Sheet1.csv --max-firms 10
"""

import csv
import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, quote_plus
import time
from typing import List, Set, Optional, Dict
import logging
import argparse
from pathlib import Path

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('scraping.log'),
        logging.StreamHandler()
    ]
)

class EmailFinder:
    def __init__(self, timeout: int = 10):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        })
        self.contact_patterns = ['/contact', '/contact-us', '/about', '/team']
    
    def find_company_website(self, company_name: str) -> Optional[str]:
        """Find company website using Google search"""
        if not company_name or company_name.strip() == '':
            return None
        
        search_query = f"{company_name} investment bank M&A"
        
        try:
            google_url = f"https://www.google.com/search?q={quote_plus(search_query)}"
            response = self.session.get(google_url, timeout=self.timeout)
            
            if response.status_code != 200:
                return None
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            for link in soup.find_all('a', href=True):
                href = link['href']
                
                if '/url?q=' in href:
                    url_start = href.find('/url?q=') + 7
                    url_end = href.find('&', url_start)
                    if url_end == -1:
                        url_end = len(href)
                    
                    url = href[url_start:url_end]
                    
                    excluded = ['google.com', 'youtube.com', 'facebook.com', 'twitter.com',
                              'linkedin.com', 'instagram.com', 'wikipedia.org']
                    
                    if any(domain in url.lower() for domain in excluded):
                        continue
                    
                    if url.startswith('http'):
                        logging.info(f"  Found: {url}")
                        return url
            
            return None
            
        except Exception as e:
            logging.error(f"Error finding website: {str(e)}")
            return None
    
    def guess_domain(self, company_name: str) -> Optional[str]:
        """Try to guess the domain from company name"""
        if not company_name:
            return None
        
        name_clean = company_name.lower()
        
        # Remove common suffixes
        for suffix in [', llc', ' llc', ', inc', ' inc', ' corp', ' capital', ' partners', ' group']:
            name_clean = name_clean.replace(suffix, '')
        
        # Clean to alphanumeric only
        domain_base = re.sub(r'[^a-z0-9]', '', name_clean)
        
        if not domain_base:
            return None
        
        # Try .com first, then .net
        for tld in ['.com', '.net']:
            test_url = f"https://{domain_base}{tld}"
            try:
                response = self.session.get(test_url, timeout=5, allow_redirects=True)
                if response.status_code == 200:
                    # Verify it's related to the company
                    if company_name.lower().split()[0] in response.text.lower():
                        logging.info(f"  Guessed: {test_url}")
                        return test_url
            except:
                continue
        
        return None
    
    def extract_emails(self, text: str) -> Set[str]:
        """Extract email addresses from text"""
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        emails = set(re.findall(email_pattern, text))
        
        # Filter out junk
        filtered = set()
        exclude = ['example.com', 'domain.com', 'test@', 'noreply', 'png', 'jpg']
        
        for email in emails:
            if any(bad in email.lower() for bad in exclude):
                continue
            if '@' in email and '.' in email.split('@')[1]:
                filtered.add(email)
        
        return filtered
    
    def get_page(self, url: str) -> Optional[str]:
        """Fetch page content"""
        try:
            response = self.session.get(url, timeout=self.timeout, allow_redirects=True)
            response.raise_for_status()
            return response.text
        except:
            return None
    
    def find_contact_pages(self, base_url: str) -> List[str]:
        """Find contact-related pages"""
        urls = [base_url]
        
        content = self.get_page(base_url)
        if not content:
            return urls
        
        soup = BeautifulSoup(content, 'html.parser')
        
        # Look for contact links
        for link in soup.find_all('a', href=True):
            href = link['href'].lower()
            text = link.get_text().lower()
            
            if 'contact' in href or 'contact' in text or 'about' in href:
                full_url = urljoin(base_url, link['href'])
                if urlparse(full_url).netloc == urlparse(base_url).netloc:
                    if full_url not in urls:
                        urls.append(full_url)
                        if len(urls) >= 4:
                            break
        
        return urls[:4]
    
    def scrape_for_emails(self, url: str) -> Dict:
        """Scrape website for emails"""
        result = {'emails': [], 'pages_checked': 0, 'error': None}
        
        if not url:
            result['error'] = 'No URL'
            return result
        
        if not url.startswith('http'):
            url = 'https://' + url
        
        all_emails = set()
        
        try:
            pages = self.find_contact_pages(url)
            
            for page_url in pages:
                content = self.get_page(page_url)
                if content:
                    result['pages_checked'] += 1
                    emails = self.extract_emails(content)
                    all_emails.update(emails)
            
            result['emails'] = sorted(list(all_emails))
            
        except Exception as e:
            result['error'] = str(e)
        
        return result
    
    def process_firm(self, company_name: str) -> Dict:
        """Full pipeline: find website → scrape emails"""
        result = {
            'firm': company_name,
            'website': '',
            'website_source': '',
            'emails': [],
            'email_count': 0,
            'pages_checked': 0,
            'error': None
        }
        
        # Step 1: Find website
        logging.info(f"Searching for website...")
        
        website = self.find_company_website(company_name)
        if website:
            result['website_source'] = 'Google'
        else:
            website = self.guess_domain(company_name)
            if website:
                result['website_source'] = 'Guessed'
        
        if not website:
            result['error'] = 'Website not found'
            return result
        
        result['website'] = website
        
        # Step 2: Scrape for emails
        scrape_result = self.scrape_for_emails(website)
        result['emails'] = scrape_result['emails']
        result['email_count'] = len(scrape_result['emails'])
        result['pages_checked'] = scrape_result['pages_checked']
        
        if scrape_result['error']:
            result['error'] = scrape_result['error']
        
        return result
    
    def process_csv(self, input_file: str, output_file: str, 
                   delay: float = 2.0, start_from: int = 0, max_firms: Optional[int] = None):
        """Process CSV file with just company names"""
        
        # Read company names
        companies = []
        with open(input_file, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            for row in reader:
                if row and row[0].strip():
                    companies.append(row[0].strip())
        
        if start_from > 0:
            companies = companies[start_from:]
            logging.info(f"Starting from firm #{start_from + 1}")
        
        if max_firms:
            companies = companies[:max_firms]
        
        total = len(companies)
        logging.info(f"Processing {total} companies...")
        logging.info(f"Delay: {delay}s between requests")
        
        results = []
        start_time = time.time()
        
        for idx, company_name in enumerate(companies, 1):
            actual_idx = start_from + idx
            logging.info(f"\n[{idx}/{total}] (#{actual_idx}) {company_name}")
            
            try:
                result = self.process_firm(company_name)
                
                results.append({
                    'Company': company_name,
                    'Website': result['website'],
                    'Website_Source': result['website_source'],
                    'Emails': '; '.join(result['emails']) if result['emails'] else '',
                    'Email_Count': result['email_count'],
                    'Pages_Checked': result['pages_checked'],
                    'Error': result['error'] or ''
                })
                
                if result['emails']:
                    logging.info(f"  ✓ {len(result['emails'])} emails: {', '.join(result['emails'])}")
                else:
                    logging.info(f"  ✗ No emails found")
                
                time.sleep(delay)
                
            except Exception as e:
                logging.error(f"Error: {str(e)}")
                results.append({
                    'Company': company_name,
                    'Website': '',
                    'Website_Source': '',
                    'Emails': '',
                    'Email_Count': 0,
                    'Pages_Checked': 0,
                    'Error': str(e)
                })
            
            # Progress every 25 firms
            if idx % 25 == 0:
                websites_found = sum(1 for r in results if r['Website'])
                emails_found = sum(1 for r in results if r['Email_Count'] > 0)
                elapsed = time.time() - start_time
                rate = idx / elapsed * 60
                eta = (total - idx) / rate if rate > 0 else 0
                
                logging.info(f"\n{'='*60}")
                logging.info(f"Progress: {idx}/{total}")
                logging.info(f"Websites: {websites_found} ({websites_found/idx*100:.1f}%)")
                logging.info(f"Emails: {emails_found} ({emails_found/idx*100:.1f}%)")
                logging.info(f"Rate: {rate:.1f}/min | ETA: {eta:.1f} min")
                logging.info(f"{'='*60}\n")
        
        # Save results
        with open(output_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=[
                'Company', 'Website', 'Website_Source', 'Emails', 
                'Email_Count', 'Pages_Checked', 'Error'
            ])
            writer.writeheader()
            writer.writerows(results)
        
        # Summary
        total_time = time.time() - start_time
        websites_found = sum(1 for r in results if r['Website'])
        emails_found = sum(1 for r in results if r['Email_Count'] > 0)
        total_emails = sum(r['Email_Count'] for r in results)
        
        logging.info(f"\n{'='*60}")
        logging.info(f"COMPLETE!")
        logging.info(f"{'='*60}")
        logging.info(f"Companies: {total}")
        logging.info(f"Websites found: {websites_found} ({websites_found/total*100:.1f}%)")
        logging.info(f"Emails found: {emails_found} ({emails_found/total*100:.1f}%)")
        logging.info(f"Total emails: {total_emails}")
        logging.info(f"Time: {total_time/60:.1f} minutes")
        logging.info(f"Results saved to: {output_file}")

def main():
    parser = argparse.ArgumentParser(description='Find websites and emails from company names')
    parser.add_argument('--input', '-i', default='m_a_george_list_-_Sheet1.csv')
    parser.add_argument('--output', '-o', default='results.csv')
    parser.add_argument('--delay', '-d', type=float, default=2.0)
    parser.add_argument('--start-from', type=int, default=0)
    parser.add_argument('--max-firms', type=int, default=None)
    parser.add_argument('--timeout', type=int, default=10)
    
    args = parser.parse_args()
    
    if not Path(args.input).exists():
        print(f"ERROR: Input file not found: {args.input}")
        return
    
    finder = EmailFinder(timeout=args.timeout)
    finder.process_csv(
        args.input,
        args.output,
        delay=args.delay,
        start_from=args.start_from,
        max_firms=args.max_firms
    )

if __name__ == '__main__':
    main()