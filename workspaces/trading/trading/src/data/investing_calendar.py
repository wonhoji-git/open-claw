"""
Investing.com 경제 캘린더 스크래핑
별 3개 (High Impact) 지표만 가져옴
"""

import requests
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from dataclasses import dataclass
import json
import logging

logger = logging.getLogger(__name__)


@dataclass
class EconomicEvent:
    """경제 지표 이벤트"""
    time: datetime      # UTC
    country: str        # US, EU, GB 등
    impact: int         # 1, 2, 3 (별 개수)
    event: str          # 이벤트 이름
    actual: str         # 실제값
    forecast: str       # 예상값
    previous: str       # 이전값


class InvestingCalendar:
    """Investing.com 경제 캘린더"""
    
    def __init__(self, avoid_minutes_before: int = 30, avoid_minutes_after: int = 60):
        self.avoid_before = avoid_minutes_before
        self.avoid_after = avoid_minutes_after
        self.cache: Dict[str, List[EconomicEvent]] = {}
        self.cache_time: Optional[datetime] = None
        self.cache_duration = timedelta(hours=24)  # 하루 1회 갱신
        
        # 주요 통화 국가 (US, EU만)
        self.target_countries = ['US', 'EU']
    
    def fetch_events(self, date: datetime = None) -> List[EconomicEvent]:
        """
        Investing.com에서 경제 지표 가져오기
        """
        if date is None:
            date = datetime.utcnow()
        
        # 캐시 확인
        cache_key = date.strftime('%Y-%m-%d')
        if (self.cache_time and 
            datetime.utcnow() - self.cache_time < self.cache_duration and
            cache_key in self.cache):
            return self.cache[cache_key]
        
        events = []
        
        try:
            # economic_events.json 파일에서 로드
            # (fetch_economic_calendar.py가 하루 1회 생성)
            events = self._load_from_file(date)
        except Exception as e:
            logger.warning(f"경제지표 로드 실패: {e}")
            events = self._get_fallback_events(date)
        
        # 캐시 저장
        self.cache[cache_key] = events
        self.cache_time = datetime.utcnow()
        
        return events
    
    def _load_from_file(self, date: datetime) -> List[EconomicEvent]:
        """
        economic_events.json 파일에서 로드
        (fetch_economic_calendar.py가 생성)
        """
        events = []
        
        # 파일 경로 (trading 폴더)
        import os
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        file_path = os.path.join(base_dir, 'economic_events.json')
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # 오늘 날짜 확인
            today_str = date.strftime('%Y-%m-%d')
            
            for e in data.get('events', []):
                if e.get('date') != today_str:
                    continue
                
                try:
                    event_time = datetime.strptime(
                        f"{e['date']} {e['time']}",
                        '%Y-%m-%d %H:%M'
                    )
                    
                    events.append(EconomicEvent(
                        time=event_time,
                        country=e.get('country', 'US'),
                        impact=e.get('impact', 3),
                        event=e.get('event', 'Unknown'),
                        actual='', forecast='', previous=''
                    ))
                except:
                    continue
            
            if events:
                logger.info(f"경제지표 파일 로드: {len(events)}개")
            else:
                logger.info("오늘 별3개 지표 없음 (파일)")
            
            # 파일 로드 성공 시 폴백하지 않음 (빈 리스트도 유효)
            return events
                
        except FileNotFoundError:
            logger.info("economic_events.json 없음, 폴백 사용")
            return self._get_fallback_events(date)
        except Exception as e:
            logger.warning(f"파일 로드 실패: {e}, 폴백 사용")
            return self._get_fallback_events(date)
    
    def _get_country_code(self, country_name: str) -> str:
        """국가명 → 국가 코드"""
        mapping = {
            'United States': 'US',
            'Eurozone': 'EU',
            'United Kingdom': 'GB',
            'Japan': 'JP',
            'Australia': 'AU',
            'Canada': 'CA',
            'Switzerland': 'CH',
            'New Zealand': 'NZ',
            'Germany': 'EU',
            'France': 'EU',
        }
        return mapping.get(country_name, '')
    
    def _get_fallback_events(self, date: datetime) -> List[EconomicEvent]:
        """
        스크래핑 실패 시 폴백 (주요 지표 시간대)
        """
        events = []
        weekday = date.weekday()
        day = date.day
        
        # NFP: 첫째주 금요일
        if weekday == 4 and day <= 7:
            events.append(EconomicEvent(
                time=datetime(date.year, date.month, date.day, 13, 30),
                country='US',
                impact=3,
                event='Nonfarm Payrolls',
                actual='', forecast='', previous=''
            ))
        
        # CPI: 보통 12-15일
        if 12 <= day <= 15:
            events.append(EconomicEvent(
                time=datetime(date.year, date.month, date.day, 13, 30),
                country='US',
                impact=3,
                event='CPI',
                actual='', forecast='', previous=''
            ))
        
        # 실업수당: 매주 목요일
        if weekday == 3:
            events.append(EconomicEvent(
                time=datetime(date.year, date.month, date.day, 13, 30),
                country='US',
                impact=3,
                event='Initial Jobless Claims',
                actual='', forecast='', previous=''
            ))
        
        return events
    
    def get_high_impact_events(self, date: datetime = None) -> List[EconomicEvent]:
        """별 3개 지표만 반환"""
        events = self.fetch_events(date)
        return [e for e in events if e.impact >= 3]
    
    def is_high_impact_time(self, dt: datetime = None) -> tuple:
        """
        현재 시간이 고영향 지표 발표 시간대인지 확인
        
        Returns:
            (is_avoid: bool, event_name: str or None)
        """
        if dt is None:
            dt = datetime.utcnow()
        
        events = self.get_high_impact_events(dt)
        
        for event in events:
            event_time = event.time
            
            # 발표 전 avoid_before분 ~ 발표 후 avoid_after분
            avoid_start = event_time - timedelta(minutes=self.avoid_before)
            avoid_end = event_time + timedelta(minutes=self.avoid_after)
            
            if avoid_start <= dt <= avoid_end:
                return (True, event.event)
        
        return (False, None)
    
    def get_next_event(self, dt: datetime = None) -> Optional[EconomicEvent]:
        """다음 고영향 지표"""
        if dt is None:
            dt = datetime.utcnow()
        
        events = self.get_high_impact_events(dt)
        
        for event in sorted(events, key=lambda x: x.time):
            if event.time > dt:
                return event
        
        return None


# 테스트
if __name__ == "__main__":
    cal = InvestingCalendar(30, 60)
    
    print("=== 오늘의 별3개 지표 ===")
    events = cal.get_high_impact_events()
    for e in events:
        print(f"{e.time.strftime('%H:%M')} [{e.country}] {e.event}")
    
    print("\n=== 현재 회피 여부 ===")
    is_avoid, event_name = cal.is_high_impact_time()
    print(f"회피: {is_avoid}, 지표: {event_name}")
