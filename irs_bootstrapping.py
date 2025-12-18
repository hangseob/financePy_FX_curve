"""
KRW IRS Curve Bootstrapping using FinancePy
- Piecewise constant instantaneous forward model
- Quarterly coupon payments
"""

import numpy as np
import pandas as pd
from datetime import date
from financepy.utils.date import Date
from financepy.utils.day_count import DayCountTypes
from financepy.utils.frequency import FrequencyTypes
from financepy.utils.calendar import CalendarTypes
from financepy.utils.bus_day_adj import BusDayAdjustTypes
from financepy.products.rates.ibor_single_curve import IborSingleCurve
from financepy.products.rates.ibor_swap import IborSwap
from financepy.products.rates.ibor_deposit import IborDeposit
from financepy.utils.global_types import SwapTypes

# 기준일 설정
valuation_date = Date(18, 12, 2024)

# 주어진 IRS 금리
irs_rates = {1: 0.02, 2: 0.04, 3: 0.05}  # 1년: 2%, 2년: 4%, 3년: 5%


def create_swap(valuation_date, tenor_years, rate):
    """IRS 스왑 생성 (3개월마다 이표 지급)"""
    # tenor를 문자열로 변환
    if tenor_years < 1:
        tenor = f"{int(tenor_years * 12)}M"
    else:
        tenor = f"{int(tenor_years)}Y"
    
    swap = IborSwap(
        effective_date=valuation_date,
        term_tenor=tenor,
        fixed_leg_type=SwapTypes.PAY,
        fixed_coupon=rate,
        fixed_freq_type=FrequencyTypes.QUARTERLY,
        fixed_dc_type=DayCountTypes.ACT_365F,
        float_freq_type=FrequencyTypes.QUARTERLY,
        float_dc_type=DayCountTypes.ACT_365F,
        notional=100_000_000,
        calendar_type=CalendarTypes.SOUTH_KOREA,
        bus_day_adjust_type=BusDayAdjustTypes.MODIFIED_FOLLOWING
    )
    return swap


def build_curve_case1(valuation_date):
    """Case 1: 주어진 만기의 IRS만 사용하여 부트스트래핑"""
    swaps = []
    
    # 1년, 2년, 3년 IRS만 사용
    for tenor, rate in irs_rates.items():
        swap = create_swap(valuation_date, tenor, rate)
        swaps.append(swap)
    
    # 커브 부트스트래핑 (Piecewise constant instantaneous forward)
    curve = IborSingleCurve(valuation_date, [], [], swaps)
    return curve


def linear_interpolate(x, x1, y1, x2, y2):
    """선형 보간"""
    return y1 + (y2 - y1) * (x - x1) / (x2 - x1)


def build_curve_case2(valuation_date):
    """Case 2: 중간 만기는 선형 보간하여 부트스트래핑"""
    swaps = []
    
    # 모든 만기에 대한 금리 설정
    tenors_and_rates = {}
    
    # 0.25, 0.5, 0.75년: 1년 금리와 동일 (2%)
    for t in [0.25, 0.5, 0.75]:
        tenors_and_rates[t] = 0.02
    
    # 1년
    tenors_and_rates[1.0] = 0.02
    
    # 1.25, 1.5, 1.75년: 1년(2%)과 2년(4%) 사이 선형 보간
    for t in [1.25, 1.5, 1.75]:
        tenors_and_rates[t] = linear_interpolate(t, 1.0, 0.02, 2.0, 0.04)
    
    # 2년
    tenors_and_rates[2.0] = 0.04
    
    # 2.25, 2.5, 2.75년: 2년(4%)과 3년(5%) 사이 선형 보간
    for t in [2.25, 2.5, 2.75]:
        tenors_and_rates[t] = linear_interpolate(t, 2.0, 0.04, 3.0, 0.05)
    
    # 3년
    tenors_and_rates[3.0] = 0.05
    
    print("\n[Case 2] 보간된 IRS 금리:")
    for tenor, rate in sorted(tenors_and_rates.items()):
        print(f"  {tenor:.2f}Y: {rate*100:.4f}%")
    
    # 스왑 생성
    for tenor, rate in sorted(tenors_and_rates.items()):
        swap = create_swap(valuation_date, tenor, rate)
        swaps.append(swap)
    
    # 커브 부트스트래핑
    curve = IborSingleCurve(valuation_date, [], [], swaps)
    return curve


def calculate_quarterly_zero_rates(curve, valuation_date):
    """0.25년부터 3년까지 매 0.25년 단위로 quarterly compounding zero rate 계산"""
    results = []
    
    for i in range(1, 13):  # 0.25, 0.5, ..., 3.0
        years = i * 0.25
        
        # 만기일 계산
        maturity_date = valuation_date.add_tenor(f"{int(years*12)}M")
        
        # Discount factor 가져오기
        df = curve.df(maturity_date)
        
        # Quarterly compounding zero rate 계산
        # (1 + r/4)^(4*t) = 1/df
        # r = 4 * ((1/df)^(1/(4*t)) - 1)
        n = 4  # quarterly compounding
        zero_rate = n * (pow(1/df, 1/(n*years)) - 1)
        
        results.append({
            'Tenor (years)': years,
            'Maturity Date': str(maturity_date),
            'Discount Factor': df,
            'Zero Rate (Quarterly, %)': zero_rate * 100
        })
    
    return pd.DataFrame(results)


def main():
    print("=" * 70)
    print("KRW IRS Curve Bootstrapping - Piecewise Constant Instantaneous Forward")
    print("=" * 70)
    print(f"\n기준일: {valuation_date}")
    print(f"\n주어진 IRS 금리:")
    for tenor, rate in irs_rates.items():
        print(f"  {tenor}년: {rate*100:.2f}%")
    
    # Case 1: 주어진 만기만 사용
    print("\n" + "=" * 70)
    print("[Case 1] 주어진 만기(1Y, 2Y, 3Y)만 사용하여 부트스트래핑")
    print("=" * 70)
    curve1 = build_curve_case1(valuation_date)
    df1 = calculate_quarterly_zero_rates(curve1, valuation_date)
    print("\nQuarterly Compounding Zero Rates:")
    print(df1.to_string(index=False))
    
    # Case 2: 선형 보간 사용
    print("\n" + "=" * 70)
    print("[Case 2] 중간 만기 선형 보간 후 부트스트래핑")
    print("=" * 70)
    curve2 = build_curve_case2(valuation_date)
    df2 = calculate_quarterly_zero_rates(curve2, valuation_date)
    print("\nQuarterly Compounding Zero Rates:")
    print(df2.to_string(index=False))
    
    # 비교 테이블
    print("\n" + "=" * 70)
    print("Zero Rate 비교 (Quarterly Compounding)")
    print("=" * 70)
    
    comparison = pd.DataFrame({
        'Tenor (Y)': df1['Tenor (years)'],
        'Case 1 (%)': df1['Zero Rate (Quarterly, %)'],
        'Case 2 (%)': df2['Zero Rate (Quarterly, %)'],
        'Diff (bps)': (df1['Zero Rate (Quarterly, %)'] - df2['Zero Rate (Quarterly, %)']) * 100
    })
    print(comparison.to_string(index=False))
    
    return df1, df2, comparison


if __name__ == "__main__":
    df1, df2, comparison = main()

