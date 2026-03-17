"""
써머타임(DST) 유틸리티

미국 DST:
- 시작: 3월 둘째 일요일 02:00
- 종료: 11월 첫째 일요일 02:00

유럽 DST:
- 시작: 3월 마지막 일요일 02:00
- 종료: 10월 마지막 일요일 03:00
"""

from datetime import datetime, timedelta
import calendar


def get_nth_weekday(year: int, month: int, weekday: int, n: int) -> int:
    """n번째 특정 요일 날짜 반환 (n=1: 첫째, n=-1: 마지막)"""
    c = calendar.Calendar(firstweekday=calendar.MONDAY)
    month_days = c.monthdatescalendar(year, month)
    
    if n > 0:
        count = 0
        for week in month_days:
            for day in week:
                if day.month == month and day.weekday() == weekday:
                    count += 1
                    if count == n:
                        return day.day
    else:
        # 마지막
        for week in reversed(month_days):
            for day in reversed(week):
                if day.month == month and day.weekday() == weekday:
                    return day.day
    return 1


def is_us_dst(dt: datetime) -> bool:
    """미국 DST 적용 여부"""
    year = dt.year
    
    # 3월 둘째 일요일
    dst_start_day = get_nth_weekday(year, 3, 6, 2)  # 6 = Sunday
    dst_start = datetime(year, 3, dst_start_day, 2, 0)
    
    # 11월 첫째 일요일
    dst_end_day = get_nth_weekday(year, 11, 6, 1)
    dst_end = datetime(year, 11, dst_end_day, 2, 0)
    
    return dst_start <= dt < dst_end


def is_eu_dst(dt: datetime) -> bool:
    """유럽 DST 적용 여부"""
    year = dt.year
    
    # 3월 마지막 일요일
    dst_start_day = get_nth_weekday(year, 3, 6, -1)
    dst_start = datetime(year, 3, dst_start_day, 2, 0)
    
    # 10월 마지막 일요일
    dst_end_day = get_nth_weekday(year, 10, 6, -1)
    dst_end = datetime(year, 10, dst_end_day, 3, 0)
    
    return dst_start <= dt < dst_end


def get_session_times(dt: datetime) -> dict:
    """
    현재 시간 기준 세션 시간 반환 (UTC 기준)
    
    아시아 (도쿄/홍콩): 써머타임 없음
    - 00:00-09:00 UTC (고정)
    
    유럽 (런던): 3월 마지막 일요일 ~ 10월 마지막 일요일
    - 겨울: 08:00-17:00 UTC
    - 여름: 07:00-16:00 UTC (-1h)
    
    미국 (뉴욕): 3월 둘째 일요일 ~ 11월 첫째 일요일
    - 겨울: 13:00-22:00 UTC
    - 여름: 12:00-21:00 UTC (-1h)
    """
    us_dst = is_us_dst(dt)
    eu_dst = is_eu_dst(dt)
    
    # 기본 세션 시간 (UTC) - 겨울
    sessions = {
        'asia': (0, 9),       # 고정 (써머타임 없음)
        'europe': (8, 17),    # 겨울
        'us': (13, 22),       # 겨울
    }
    
    # 유럽 DST (여름)
    if eu_dst:
        sessions['europe'] = (7, 16)
    
    # 미국 DST (여름)
    if us_dst:
        sessions['us'] = (12, 21)
    
    return sessions


def get_current_session(dt: datetime) -> tuple:
    """
    현재 세션 반환
    
    Returns:
        (session_name, is_observation, minutes_until_end, is_dst_info)
    """
    hour = dt.hour
    minute = dt.minute
    
    sessions = get_session_times(dt)
    
    current_session = 'closed'
    session_start = 0
    session_end = 0
    
    for name, (start, end) in sessions.items():
        if start <= hour < end:
            current_session = name
            session_start = start
            session_end = end
            break
    
    if current_session == 'closed':
        return 'closed', False, 0, sessions
    
    # 관찰 시간 (장 초반 60분)
    minutes_since_open = (hour - session_start) * 60 + minute
    is_observation = minutes_since_open < 60
    
    # 세션 종료까지
    minutes_until_end = (session_end - hour) * 60 - minute
    
    return current_session, is_observation, minutes_until_end, sessions


def test():
    """테스트"""
    # 겨울 (DST 없음)
    winter = datetime(2026, 1, 15, 14, 0)
    print(f"겨울 (1/15 14:00 UTC):")
    print(f"  미국 DST: {is_us_dst(winter)}")
    print(f"  유럽 DST: {is_eu_dst(winter)}")
    print(f"  세션: {get_session_times(winter)}")
    
    # 여름 (DST 적용)
    summer = datetime(2026, 7, 15, 14, 0)
    print(f"\n여름 (7/15 14:00 UTC):")
    print(f"  미국 DST: {is_us_dst(summer)}")
    print(f"  유럽 DST: {is_eu_dst(summer)}")
    print(f"  세션: {get_session_times(summer)}")
    
    # 현재
    now = datetime.utcnow()
    session, is_obs, mins_left, times = get_current_session(now)
    print(f"\n현재 ({now.strftime('%m/%d %H:%M')} UTC):")
    print(f"  세션: {session}")
    print(f"  관찰: {is_obs}")
    print(f"  세션 시간: {times}")


if __name__ == "__main__":
    test()
