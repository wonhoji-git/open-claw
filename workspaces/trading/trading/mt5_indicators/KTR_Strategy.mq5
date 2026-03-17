//+------------------------------------------------------------------+
//|                                                  KTR_Strategy.mq5 |
//|                                              김직선 KTR 전략 표시  |
//|                                                                    |
//| 표시 항목:                                                         |
//| - BB2 (4,4,open) - 김직선 핵심 밴드 (노란색)                       |
//| - MA20, MA60, MA120                                               |
//| - 지지/저항선 (20봉 피봇)                                          |
//| - KTR 구간 (6레벨)                                                 |
//| - 시그널 화살표                                                    |
//+------------------------------------------------------------------+
#property copyright "KTR Trading Bot"
#property version   "1.0"
#property indicator_chart_window
#property indicator_buffers 15
#property indicator_plots   12

//--- BB2 (4,4) 김직선 핵심 - 빨강
#property indicator_label1  "BB2 Upper (4,4)"
#property indicator_type1   DRAW_LINE
#property indicator_color1  clrRed
#property indicator_style1  STYLE_SOLID
#property indicator_width1  2

#property indicator_label2  "BB2 Lower (4,4)"
#property indicator_type2   DRAW_LINE
#property indicator_color2  clrRed
#property indicator_style2  STYLE_SOLID
#property indicator_width2  2

#property indicator_label3  "BB2 Mid (4,4)"
#property indicator_type3   DRAW_LINE
#property indicator_color3  clrRed
#property indicator_style3  STYLE_DOT
#property indicator_width3  1

//--- MA 라인들
#property indicator_label4  "MA20"
#property indicator_type4   DRAW_LINE
#property indicator_color4  clrDodgerBlue
#property indicator_style4  STYLE_SOLID
#property indicator_width4  1

#property indicator_label5  "MA60"
#property indicator_type5   DRAW_LINE
#property indicator_color5  clrOrange
#property indicator_style5  STYLE_SOLID
#property indicator_width5  1

#property indicator_label6  "MA120"
#property indicator_type6   DRAW_LINE
#property indicator_color6  clrMagenta
#property indicator_style6  STYLE_SOLID
#property indicator_width6  1

//--- 지지/저항선 (사용 안 함 - OBJ_HLINE으로 대체)
#property indicator_label7  "Resistance"
#property indicator_type7   DRAW_NONE
#property indicator_color7  clrRed
#property indicator_style7  STYLE_DASH
#property indicator_width7  1

#property indicator_label8  "Support"
#property indicator_type8   DRAW_NONE
#property indicator_color8  clrLime
#property indicator_style8  STYLE_DASH
#property indicator_width8  1

//--- BB1 (20,2) 일반 - 흰색
#property indicator_label9  "BB1 Upper (20,2)"
#property indicator_type9   DRAW_LINE
#property indicator_color9  clrWhite
#property indicator_style9  STYLE_SOLID
#property indicator_width9  1

#property indicator_label10 "BB1 Lower (20,2)"
#property indicator_type10  DRAW_LINE
#property indicator_color10 clrWhite
#property indicator_style10 STYLE_SOLID
#property indicator_width10 1

#property indicator_label11 "BB1 Mid (20,2)"
#property indicator_type11  DRAW_LINE
#property indicator_color11 clrWhite
#property indicator_style11 STYLE_DOT
#property indicator_width11 1

//--- 시그널 화살표
#property indicator_label12 "Signal"
#property indicator_type12  DRAW_ARROW
#property indicator_color12 clrYellow
#property indicator_width12 3

//--- 입력 파라미터
input int      BB2_Period = 4;         // BB2 기간 (김직선 핵심)
input double   BB2_Std = 4.0;          // BB2 표준편차 (김직선 핵심)
input int      MA20_Period = 20;       // MA20 기간
input int      MA60_Period = 60;       // MA60 기간
input int      MA120_Period = 120;     // MA120 기간
input int      Pivot_Period = 20;      // 피봇 계산 봉수
input bool     Show_Signals = true;    // 시그널 표시
input bool     Show_KTR_Zones = false; // KTR 구간 표시 (기본: OFF)

//--- 버퍼
double BB2_Upper[];
double BB2_Lower[];
double BB2_Mid[];
double MA20_Buffer[];
double MA60_Buffer[];
double MA120_Buffer[];
double Resistance[];
double Support[];
double BB1_Upper[];
double BB1_Lower[];
double BB1_Mid[];
double Signal[];
double KTR_Buffer[];
double Pivot_High[];
double Pivot_Low[];

//--- 핸들
int ma20_handle, ma60_handle, ma120_handle;

//+------------------------------------------------------------------+
int OnInit()
{
   //--- 버퍼 매핑
   SetIndexBuffer(0, BB2_Upper, INDICATOR_DATA);
   SetIndexBuffer(1, BB2_Lower, INDICATOR_DATA);
   SetIndexBuffer(2, BB2_Mid, INDICATOR_DATA);
   SetIndexBuffer(3, MA20_Buffer, INDICATOR_DATA);
   SetIndexBuffer(4, MA60_Buffer, INDICATOR_DATA);
   SetIndexBuffer(5, MA120_Buffer, INDICATOR_DATA);
   SetIndexBuffer(6, Resistance, INDICATOR_DATA);
   SetIndexBuffer(7, Support, INDICATOR_DATA);
   SetIndexBuffer(8, BB1_Upper, INDICATOR_DATA);
   SetIndexBuffer(9, BB1_Lower, INDICATOR_DATA);
   SetIndexBuffer(10, BB1_Mid, INDICATOR_DATA);
   SetIndexBuffer(11, Signal, INDICATOR_DATA);
   SetIndexBuffer(12, KTR_Buffer, INDICATOR_CALCULATIONS);
   SetIndexBuffer(13, Pivot_High, INDICATOR_CALCULATIONS);
   SetIndexBuffer(14, Pivot_Low, INDICATOR_CALCULATIONS);
   
   //--- 시그널 화살표 설정
   PlotIndexSetInteger(11, PLOT_ARROW, 159);  // 원형 마커
   PlotIndexSetDouble(11, PLOT_EMPTY_VALUE, 0);
   
   //--- MA 핸들 생성
   ma20_handle = iMA(_Symbol, PERIOD_CURRENT, MA20_Period, 0, MODE_SMA, PRICE_CLOSE);
   ma60_handle = iMA(_Symbol, PERIOD_CURRENT, MA60_Period, 0, MODE_SMA, PRICE_CLOSE);
   ma120_handle = iMA(_Symbol, PERIOD_CURRENT, MA120_Period, 0, MODE_SMA, PRICE_CLOSE);
   
   //--- 표시 이름
   IndicatorSetString(INDICATOR_SHORTNAME, "KTR Strategy (BB2: 4,4,open)");
   
   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
int OnCalculate(const int rates_total,
                const int prev_calculated,
                const datetime &time[],
                const double &open[],
                const double &high[],
                const double &low[],
                const double &close[],
                const long &tick_volume[],
                const long &volume[],
                const int &spread[])
{
   if(rates_total < BB2_Period + Pivot_Period)
      return(0);
   
   int start = prev_calculated > 0 ? prev_calculated - 1 : BB2_Period;
   
   //--- MA 복사
   CopyBuffer(ma20_handle, 0, 0, rates_total, MA20_Buffer);
   CopyBuffer(ma60_handle, 0, 0, rates_total, MA60_Buffer);
   CopyBuffer(ma120_handle, 0, 0, rates_total, MA120_Buffer);
   
   for(int i = start; i < rates_total; i++)
   {
      //--- BB2 계산 (open 가격 기준 - 김직선 핵심!)
      double sum = 0, sum_sq = 0;
      for(int j = 0; j < BB2_Period; j++)
      {
         sum += open[i - j];
         sum_sq += open[i - j] * open[i - j];
      }
      double avg = sum / BB2_Period;
      double variance = (sum_sq / BB2_Period) - (avg * avg);
      double std = MathSqrt(variance);
      
      BB2_Mid[i] = avg;
      BB2_Upper[i] = avg + BB2_Std * std;
      BB2_Lower[i] = avg - BB2_Std * std;
      
      //--- KTR 계산
      KTR_Buffer[i] = (BB2_Upper[i] - BB2_Lower[i]) / 2;
      
      //--- BB1 (20,2) 계산 (close 가격 기준)
      if(i >= 20)
      {
         double sum1 = 0, sum_sq1 = 0;
         for(int j = 0; j < 20; j++)
         {
            sum1 += close[i - j];
            sum_sq1 += close[i - j] * close[i - j];
         }
         double avg1 = sum1 / 20;
         double variance1 = (sum_sq1 / 20) - (avg1 * avg1);
         double std1 = MathSqrt(variance1);
         
         BB1_Mid[i] = avg1;
         BB1_Upper[i] = avg1 + 2.0 * std1;
         BB1_Lower[i] = avg1 - 2.0 * std1;
      }
      
      //--- 피봇 지지/저항 (20봉)
      if(i >= Pivot_Period)
      {
         double highest = high[i - 1];
         double lowest = low[i - 1];
         for(int j = 1; j < Pivot_Period; j++)
         {
            if(high[i - j] > highest) highest = high[i - j];
            if(low[i - j] < lowest) lowest = low[i - j];
         }
         Pivot_High[i] = highest;
         Pivot_Low[i] = lowest;
         Resistance[i] = highest;
         Support[i] = lowest;
      }
      
      //--- 시그널 체크 (더+지+추)
      Signal[i] = 0;
      if(Show_Signals && i >= Pivot_Period + 1)
      {
         bool bb_touch_upper = high[i] >= BB2_Upper[i];
         bool bb_touch_lower = low[i] <= BB2_Lower[i];
         
         bool near_resistance = MathAbs(high[i] - Resistance[i]) / Resistance[i] < 0.002;
         bool near_support = MathAbs(low[i] - Support[i]) / Support[i] < 0.002;
         
         double ma20 = MA20_Buffer[i];
         double ma20_prev = MA20_Buffer[i - 1];
         bool uptrend = ma20 > ma20_prev;
         bool downtrend = ma20 < ma20_prev;
         
         //--- Long 시그널: BB하단 터치 + 지지선 근처 + 상승추세
         if(bb_touch_lower && near_support && uptrend)
         {
            Signal[i] = low[i] - KTR_Buffer[i] * 0.5;  // 캔들 아래에 표시
            PlotIndexSetInteger(11, PLOT_ARROW, 233);   // 위 화살표
            PlotIndexSetInteger(11, PLOT_LINE_COLOR, clrLime);
         }
         //--- Short 시그널: BB상단 터치 + 저항선 근처 + 하락추세
         else if(bb_touch_upper && near_resistance && downtrend)
         {
            Signal[i] = high[i] + KTR_Buffer[i] * 0.5;  // 캔들 위에 표시
            PlotIndexSetInteger(11, PLOT_ARROW, 234);    // 아래 화살표
            PlotIndexSetInteger(11, PLOT_LINE_COLOR, clrRed);
         }
      }
   }
   
   //--- KTR 6구간 표시 (마지막 봉 기준)
   if(Show_KTR_Zones && rates_total > 0)
   {
      DrawKTRZones(rates_total - 1, close[rates_total - 1], KTR_Buffer[rates_total - 1]);
   }
   
   return(rates_total);
}

//+------------------------------------------------------------------+
void DrawKTRZones(int bar, double price, double ktr)
{
   //--- 기존 객체 삭제
   ObjectsDeleteAll(0, "KTR_L");
   ObjectsDeleteAll(0, "KTR_SR");
   
   if(ktr <= 0) return;
   
   //--- 지지/저항 수평선 (20봉 기준)
   if(bar > 0 && Pivot_High[bar] > 0)
   {
      // 저항선 (빨강 점선)
      ObjectCreate(0, "KTR_SR_Resistance", OBJ_HLINE, 0, 0, Pivot_High[bar]);
      ObjectSetInteger(0, "KTR_SR_Resistance", OBJPROP_COLOR, clrRed);
      ObjectSetInteger(0, "KTR_SR_Resistance", OBJPROP_STYLE, STYLE_DASH);
      ObjectSetInteger(0, "KTR_SR_Resistance", OBJPROP_WIDTH, 1);
      ObjectSetString(0, "KTR_SR_Resistance", OBJPROP_TEXT, "Resistance (20봉)");
      
      // 지지선 (초록 점선)
      ObjectCreate(0, "KTR_SR_Support", OBJ_HLINE, 0, 0, Pivot_Low[bar]);
      ObjectSetInteger(0, "KTR_SR_Support", OBJPROP_COLOR, clrLime);
      ObjectSetInteger(0, "KTR_SR_Support", OBJPROP_STYLE, STYLE_DASH);
      ObjectSetInteger(0, "KTR_SR_Support", OBJPROP_WIDTH, 1);
      ObjectSetString(0, "KTR_SR_Support", OBJPROP_TEXT, "Support (20봉)");
   }
   
   //--- 6레벨 구간 그리기
   double levels[6];
   color colors[6] = {clrDarkGreen, clrGreen, clrLime, clrYellow, clrOrange, clrRed};
   string names[6] = {"L1 (3%)", "L2 (5%)", "L3 (7%)", "L4 (11%)", "L5 (17%)", "L6 (31%)"};
   double ratios[6] = {0.03, 0.05, 0.07, 0.11, 0.17, 0.31};
   
   double cumulative = 0;
   for(int i = 0; i < 6; i++)
   {
      cumulative += ratios[i];
      levels[i] = cumulative;
   }
   
   //--- 현재가 기준 위/아래 KTR 구간 라인
   for(int i = 0; i < 6; i++)
   {
      double offset = ktr * levels[i] * 2;  // 양방향
      
      // 위쪽 라인
      string name_up = "KTR_L" + IntegerToString(i+1) + "_UP";
      ObjectCreate(0, name_up, OBJ_HLINE, 0, 0, price + offset);
      ObjectSetInteger(0, name_up, OBJPROP_COLOR, colors[i]);
      ObjectSetInteger(0, name_up, OBJPROP_STYLE, STYLE_DOT);
      ObjectSetInteger(0, name_up, OBJPROP_WIDTH, 1);
      ObjectSetString(0, name_up, OBJPROP_TEXT, names[i]);
      
      // 아래쪽 라인
      string name_dn = "KTR_L" + IntegerToString(i+1) + "_DN";
      ObjectCreate(0, name_dn, OBJ_HLINE, 0, 0, price - offset);
      ObjectSetInteger(0, name_dn, OBJPROP_COLOR, colors[i]);
      ObjectSetInteger(0, name_dn, OBJPROP_STYLE, STYLE_DOT);
      ObjectSetInteger(0, name_dn, OBJPROP_WIDTH, 1);
      ObjectSetString(0, name_dn, OBJPROP_TEXT, names[i]);
   }
}

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   //--- 객체 삭제
   ObjectsDeleteAll(0, "KTR_L");
   ObjectsDeleteAll(0, "KTR_SR");
   
   //--- 핸들 해제
   IndicatorRelease(ma20_handle);
   IndicatorRelease(ma60_handle);
   IndicatorRelease(ma120_handle);
}
//+------------------------------------------------------------------+
