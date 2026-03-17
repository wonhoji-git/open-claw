"""
경제지표 캘린더 - 별3개 중요 지표

미국 주요 지표 (UTC 시간):
- NFP: 매월 첫째주 금요일 13:30
- CPI: 매월 12-15일경 13:30
- FOMC: 연 8회 19:00
- GDP: 분기별 13:30
- 소매판매: 매월 중순 13:30
- ISM: 매월 초 15:00
- 실업수당: 매주 목요일 13:30
"""

from datetime import datetime, timedelta
from typing import List, Tuple
import calendar


class EconomicCalendar:
    """경제지표 캘린더"""
    
    def __init__(self, avoid_minutes_before: int = 30, avoid_minutes_after: int = 60):
        """
        Args:
            avoid_minutes_before: 지표 발표 전 회피 시간 (분)
            avoid_minutes_after: 지표 발표 후 회피 시간 (분)
        """
        self.avoid_before = avoid_minutes_before
        self.avoid_after = avoid_minutes_after
    
    def get_first_friday(self, year: int, month: int) -> int:
        """해당 월의 첫째주 금요일 날짜"""
        c = calendar.Calendar(firstweekday=calendar.MONDAY)
        monthcal = c.monthdatescalendar(year, month)
        
        for week in monthcal:
            for day in week:
                if day.weekday() == 4 and day.month == month:  # Friday
                    return day.day
        return 1
    
    def get_fomc_dates(self, year: int) -> List[Tuple[int, int]]:
        """FOMC 회의 날짜 (대략적인 스케줄)"""
        # 실제로는 연초에 발표되는 정확한 일정 사용해야 함
        # 대략 1,3,5,6,7,9,11,12월 셋째주 수요일
        fomc_months = [1, 3, 5, 6, 7, 9, 11, 12]
        dates = []
        
        for month in fomc_months:
            # 셋째주 수요일 추정
            c = calendar.Calendar(firstweekday=calendar.MONDAY)
            monthcal = c.monthdatescalendar(year, month)
            
            wednesday_count = 0
            for week in monthcal:
                for day in week:
                    if day.weekday() == 2 and day.month == month:  # Wednesday
                        wednesday_count += 1
                        if wednesday_count == 3:
                            dates.append((month, day.day))
                            break
                if wednesday_count == 3:
                    break
        
        return dates
    
    def get_high_impact_events(self, year: int, month: int) -> List[datetime]:
        """
        해당 월의 별3개 지표 발표 시간 (UTC)
        """
        events = []
        
        # 1. NFP - 첫째주 금요일 13:30 UTC
        nfp_day = self.get_first_friday(year, month)
        events.append(datetime(year, month, nfp_day, 13, 30))
        
        # 2. CPI - 12-15일경 13:30 UTC (대략 13일로 설정)
        events.append(datetime(year, month, 13, 13, 30))
        
        # 3. PPI - CPI 하루 전 또는 후 13:30 UTC (12일로 설정)
        events.append(datetime(year, month, 12, 13, 30))
        
        # 4. 소매판매 - 16일경 13:30 UTC
        events.append(datetime(year, month, 16, 13, 30))
        
        # 5. ISM 제조업 - 첫 영업일 15:00 UTC
        events.append(datetime(year, month, 2, 15, 0))
        
        # 6. ISM 비제조업 - 3일경 15:00 UTC
        events.append(datetime(year, month, 4, 15, 0))
        
        # 7. FOMC - 해당 월에 있으면 추가
        fomc_dates = self.get_fomc_dates(year)
        for fomc_month, fomc_day in fomc_dates:
            if fomc_month == month:
                events.append(datetime(year, month, fomc_day, 19, 0))
        
        # 8. 실업수당청구 - 매주 목요일 13:30 UTC
        c = calendar.Calendar(firstweekday=calendar.MONDAY)
        monthcal = c.monthdatescalendar(year, month)
        for week in monthcal:
            for day in week:
                if day.weekday() == 3 and day.month == month:  # Thursday
                    events.append(datetime(year, month, day.day, 13, 30))
        
        # 9. GDP - 분기 마지막 달 말 13:30 UTC (1,4,7,10월)
        if month in [1, 4, 7, 10]:
            events.append(datetime(year, month, 28, 13, 30))
        
        return events
    
    def is_high_impact_time(self, dt: datetime) -> Tuple[bool, str]:
        """
        해당 시간이 중요 지표 발표 전후인지 확인
        
        Returns:
            (회피 여부, 지표명)
        """
        year = dt.year
        month = dt.month
        
        events = self.get_high_impact_events(year, month)
        
        # 이전 달, 다음 달 이벤트도 포함 (월 경계 처리)
        if month > 1:
            events.extend(self.get_high_impact_events(year, month - 1))
        else:
            events.extend(self.get_high_impact_events(year - 1, 12))
        
        if month < 12:
            events.extend(self.get_high_impact_events(year, month + 1))
        else:
            events.extend(self.get_high_impact_events(year + 1, 1))
        
        for event_time in events:
            # 발표 전후 회피 시간 체크
            avoid_start = event_time - timedelta(minutes=self.avoid_before)
            avoid_end = event_time + timedelta(minutes=self.avoid_after)
            
            if avoid_start <= dt <= avoid_end:
                # 지표명 추정
                hour = event_time.hour
                day = event_time.day
                
                if hour == 19:
                    indicator = "FOMC"
                elif day <= 7 and event_time.weekday() == 4:
                    indicator = "NFP"
                elif day in [12, 13]:
                    indicator = "CPI/PPI"
                elif hour == 15:
                    indicator = "ISM"
                elif event_time.weekday() == 3:
                    indicator = "실업수당"
                elif day == 16:
                    indicator = "소매판매"
                elif day == 28:
                    indicator = "GDP"
                else:
                    indicator = "지표"
                
                return True, indicator
        
        return False, ""
    
    def get_avoid_periods(self, start: datetime, end: datetime) -> List[Tuple[datetime, datetime, str]]:
        """
        기간 내 회피해야 할 시간대 리스트
        """
        periods = []
        
        current_year = start.year
        current_month = start.month
        
        while datetime(current_year, current_month, 1) <= end:
            events = self.get_high_impact_events(current_year, current_month)
            
            for event_time in events:
                avoid_start = event_time - timedelta(minutes=self.avoid_before)
                avoid_end = event_time + timedelta(minutes=self.avoid_after)
                
                if avoid_start >= start and avoid_end <= end:
                    # 지표명
                    is_avoid, indicator = self.is_high_impact_time(event_time)
                    periods.append((avoid_start, avoid_end, indicator))
            
            # 다음 달
            current_month += 1
            if current_month > 12:
                current_month = 1
                current_year += 1
        
        return periods


def test():
    """테스트"""
    cal = EconomicCalendar(avoid_minutes_before=30, avoid_minutes_after=60)
    
    # 2026년 2월 이벤트
    events = cal.get_high_impact_events(2026, 2)
    
    print("2026년 2월 별3개 지표:")
    for event in sorted(events):
        is_avoid, indicator = cal.is_high_impact_time(event)
        print(f"  {event.strftime('%m/%d %H:%M')} UTC - {indicator}")
    
    # 특정 시간 체크
    test_times = [
        datetime(2026, 2, 6, 13, 30),  # NFP
        datetime(2026, 2, 6, 14, 0),   # NFP 직후
        datetime(2026, 2, 6, 10, 0),   # 일반 시간
    ]
    
    print("\n시간별 체크:")
    for t in test_times:
        is_avoid, indicator = cal.is_high_impact_time(t)
        status = f"회피 ({indicator})" if is_avoid else "OK"
        print(f"  {t.strftime('%m/%d %H:%M')} UTC - {status}")


if __name__ == "__main__":
    test()
