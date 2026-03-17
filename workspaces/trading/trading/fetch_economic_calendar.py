"""
Investing.com 경제 캘린더 스크래핑
하루 1회 실행 → economic_events.json 저장

사용법:
    python fetch_economic_calendar.py

cron 예시 (매일 06:00):
    0 6 * * * python /path/to/fetch_economic_calendar.py
"""

import json
import logging
from datetime import datetime
from pathlib import Path

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

# 저장 경로
OUTPUT_FILE = Path(__file__).parent / "economic_events.json"

# 대상 국가
TARGET_COUNTRIES = ['US', 'EU']


def get_country_code(country_name: str) -> str:
    """국가명 → 코드"""
    mapping = {
        'United States': 'US',
        'Eurozone': 'EU',
        'European Union': 'EU',
        'Germany': 'EU',
        'France': 'EU',
        'Italy': 'EU',
        'Spain': 'EU',
    }
    return mapping.get(country_name, '')


def scrape_investing():
    """Investing.com 스크래핑 (Selenium)"""
    events = []
    driver = None
    
    try:
        from selenium import webdriver
        from selenium.webdriver.common.by import By
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        from webdriver_manager.chrome import ChromeDriverManager
        from bs4 import BeautifulSoup
        
        logger.info("Selenium 시작...")
        
        # Chrome 헤드리스
        options = Options()
        options.add_argument('--headless')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-gpu')
        options.add_argument('--disable-software-rasterizer')
        options.add_argument('--disable-extensions')
        options.add_argument('--window-size=1920,1080')
        options.add_argument('--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
        
        # webdriver-manager로 자동 설치
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
        driver.set_page_load_timeout(30)
        driver.get("https://www.investing.com/economic-calendar/")
        
        logger.info("페이지 로드 대기...")
        
        # 테이블 로드 대기
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "tr.js-event-item"))
        )
        
        # 파싱
        soup = BeautifulSoup(driver.page_source, 'html.parser')
        rows = soup.find_all('tr', {'class': 'js-event-item'})
        
        logger.info(f"{len(rows)}개 이벤트 발견")
        
        today = datetime.now().strftime('%Y-%m-%d')
        
        for row in rows:
            try:
                # 별 3개 체크
                sentiment_cell = row.find('td', {'class': 'sentiment'})
                if not sentiment_cell:
                    continue
                
                bulls = sentiment_cell.find_all('i', class_=lambda x: x and 'bull' in str(x).lower())
                if len(bulls) < 3:
                    continue
                
                # 국가 체크
                flag_cell = row.find('td', {'class': 'flagCur'})
                if not flag_cell:
                    continue
                
                flag_span = flag_cell.find('span')
                country = flag_span.get('title', '') if flag_span else ''
                country_code = get_country_code(country)
                
                if country_code not in TARGET_COUNTRIES:
                    continue
                
                # 시간
                time_cell = row.find('td', {'class': 'time'})
                if not time_cell:
                    continue
                time_str = time_cell.text.strip()
                if not time_str or time_str in ['--', 'All Day', 'Tentative']:
                    continue
                
                # 이벤트명
                event_cell = row.find('td', {'class': 'event'})
                event_name = event_cell.text.strip() if event_cell else 'Unknown'
                
                events.append({
                    'date': today,
                    'time': time_str,
                    'country': country_code,
                    'event': event_name,
                    'impact': 3
                })
                
            except Exception as e:
                continue
        
        logger.info(f"별3개 US/EU 지표: {len(events)}개")
        
    except ImportError as e:
        logger.error(f"패키지 미설치: {e}")
        logger.error("pip install selenium beautifulsoup4 webdriver-manager")
        return get_fallback_events()
    except Exception as e:
        logger.error(f"스크래핑 실패: {e}")
        return get_fallback_events()
    finally:
        if driver:
            driver.quit()
    
    return events if events else get_fallback_events()


def get_fallback_events():
    """폴백: 주요 지표 스케줄"""
    from datetime import datetime
    import calendar
    
    events = []
    now = datetime.now()
    today = now.strftime('%Y-%m-%d')
    weekday = now.weekday()  # 0=월, 4=금
    day = now.day
    month = now.month
    year = now.year
    
    # NFP: 첫째주 금요일 (day <= 7, 금요일)
    if weekday == 4 and day <= 7:
        events.append({'date': today, 'time': '13:30', 'country': 'US', 'event': 'Nonfarm Payrolls', 'impact': 3})
    
    # CPI: 12-15일
    if 12 <= day <= 15:
        events.append({'date': today, 'time': '13:30', 'country': 'US', 'event': 'CPI m/m', 'impact': 3})
    
    # 실업수당: 매주 목요일
    if weekday == 3:
        events.append({'date': today, 'time': '13:30', 'country': 'US', 'event': 'Unemployment Claims', 'impact': 3})
    
    # FOMC: 셋째주 수요일 (day 15-21, 수요일)
    if weekday == 2 and 15 <= day <= 21:
        if month in [1, 3, 5, 6, 7, 9, 11, 12]:
            events.append({'date': today, 'time': '19:00', 'country': 'US', 'event': 'FOMC Statement', 'impact': 3})
    
    # PPI: 11-14일
    if 11 <= day <= 14:
        events.append({'date': today, 'time': '13:30', 'country': 'US', 'event': 'PPI m/m', 'impact': 3})
    
    # 소매판매: 15-18일
    if 15 <= day <= 18:
        events.append({'date': today, 'time': '13:30', 'country': 'US', 'event': 'Retail Sales m/m', 'impact': 3})
    
    if events:
        logger.info(f"폴백 사용: {len(events)}개 지표")
    else:
        logger.info("오늘 주요 지표 없음")
    
    return events


def save_events(events: list):
    """JSON 파일 저장"""
    data = {
        'updated': datetime.now().isoformat(),
        'events': events
    }
    
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    
    logger.info(f"저장: {OUTPUT_FILE}")


def main():
    logger.info("=== 경제 캘린더 스크래핑 시작 ===")
    
    events = scrape_investing()
    
    if events:
        save_events(events)
        print(f"\n오늘의 별3개 지표 ({len(events)}개):")
        for e in events:
            print(f"  {e['time']} [{e['country']}] {e['event']}")
    else:
        # 빈 파일 저장 (오늘 지표 없음)
        save_events([])
        print("\n오늘 US/EU 별3개 지표 없음")
    
    logger.info("=== 완료 ===")


if __name__ == "__main__":
    main()
