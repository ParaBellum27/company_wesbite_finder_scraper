cd ~/Desktop/perso_git/company_wesbite_finder_scraper

# 1. Create virtual environment (fixes Mac Python issue)
python3 -m venv venv

# 2. Activate it
source venv/bin/activate

# 3. Install packages
pip install requests beautifulsoup4 lxml

# 4. Copy scraper.py and your CSV into this folder

# 5. Test with 5 companies
python scraper.py --input m_a_george_list_-_Sheet1.csv --max-firms 5

# 6. If it works, run all 463 companies
python scraper.py --input m_a_george_list_-_Sheet1.csv