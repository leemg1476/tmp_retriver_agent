"""Shared indicator list exports for market research prompts.

This module bridges to the model-specific indicator list file stored under
`gpt-5-mini/indicator_list.py` (hyphenated folder names are not importable via
regular dotted module paths).
"""

# Define indicator mappings
YFINANCE_INDICATORS = {
    "vix": ("^VIX", "VIX 변동성 지수"),
    "treasury_10y": ("^TNX", "미국 10년물 국채 수익률"),
    "usd_krw": ("KRW=X", "USD/KRW 환율"),
    "gold": ("GC=F", "금 선물 가격"),
    "crude_oil": ("CL=F", "WTI 원유 선물 가격"),
    "bdi": ("BDRY", "벌틱운임지수 ETF(대체지표)"),
    "us_dxy": ("DX-Y.NYB", "달러 인덱스(DXY)"),
    "korea_kospi_index": ("^KS11", "코스피 지수"),
    "korea_kosdaq_index": ("^KQ11", "코스닥 지수"),
    "us_nasdaq_index": ("^IXIC", "나스닥 지수"),
    "us_snp500_index": ("^GSPC", "S&P500 지수"),
    "us_sox_index": ("^SOX", "필라델피아 반도체 지수(SOX)"),
    "us_ndx_index": ("^NDX", "나스닥100 지수(NDX)"),
    "us_russell_2000": ("^RUT", "러셀2000 지수(경기민감/리스크온 보조)"),
    "us_semiconductor_etf_soxx": ("SOXX", "반도체 ETF(SOXX)"),
    "us_semiconductor_etf_smh": ("SMH", "반도체 ETF(SMH)"),
    # --- 변동성/리스크 심리 ---
    "vix9d": ("^VIX9D", "VIX 9D(초단기 변동성)"),
    "vvix": ("^VVIX", "VVIX(VIX의 변동성)"),
    "vxn": ("^VXN", "나스닥 변동성 지수(VXN)"),
    # --- 금리(프록시) / 듀레이션 민감 ---
    "treasury_5y": ("^FVX", "미국 5년물 국채 수익률"),
    "treasury_30y": ("^TYX", "미국 30년물 국채 수익률"),
    "us_long_bond_etf": ("TLT", "미국 장기국채 ETF(TLT)"),
    "us_mid_bond_etf": ("IEF", "미국 중기국채 ETF(IEF)"),
    "us_tips_etf": ("TIP", "미국 물가연동채 ETF(TIP)"),
    # --- 크레딧/스프레드(프록시) ---
    "us_high_yield_etf": ("HYG", "미국 하이일드 회사채 ETF(HYG)"),
    "us_investment_grade_etf": ("LQD", "미국 투자등급 회사채 ETF(LQD)"),
    # --- 원자재(제조/전자 수요·원가) ---
    "copper": ("HG=F", "구리 선물(경기/제조업 프록시)"),
    "silver": ("SI=F", "은 선물(산업+귀금속)"),
    "natgas": ("NG=F", "천연가스 선물(에너지 비용)"),
    "brent_oil": ("BZ=F", "브렌트유 선물(유가 보조축)"),
    # --- FX(아시아/달러 스트레스) ---
    "usd_jpy": ("JPY=X", "USD/JPY(엔화)"),
    "usd_cny": ("CNY=X", "USD/CNY(위안화)"),
    "usd_twd": ("TWD=X", "USD/TWD(대만달러)"),
    "eur_usd": ("EURUSD=X", "유로/달러 환율"),
    # --- 섹터/산업 프록시 (코스피200 업종 연동) ---
    "korea_kospi200_index": ("^KS200", "코스피200 지수"),
    # 반도체/IT 하드웨어
    "taiwan_equity_etf": ("EWT", "대만 대형주 ETF(파운드리/반도체 밸류체인 프록시)"),
    # 자동차/2차전지
    "global_auto_etf": ("CARZ", "글로벌 자동차 ETF"),
    "lithium_battery_etf": ("LIT", "리튬·배터리 밸류체인 ETF"),
    # 에너지/정유/화학
    "us_energy_sector_etf": ("XLE", "미국 에너지 섹터 ETF"),
    "us_oil_services_etf": ("OIH", "미국 오일서비스 ETF"),
    # 철강/소재
    "us_materials_sector_etf": ("XLB", "미국 소재 섹터 ETF"),
    "global_steel_etf": ("SLX", "글로벌 철강 ETF"),
    "us_metals_mining_etf": ("XME", "미국 금속·광업 ETF"),
    # 조선/운송/물류
    "us_transport_sector_etf": ("IYT", "미국 운송 섹터 ETF"),
    "global_shipping_etf": ("SEA", "글로벌 해운 ETF"),
    # 금융
    "us_financial_sector_etf": ("XLF", "미국 금융 섹터 ETF"),
    "us_regional_bank_etf": ("KRE", "미국 지역은행 ETF"),
    # 헬스케어/바이오
    "us_healthcare_sector_etf": ("XLV", "미국 헬스케어 섹터 ETF"),
    "us_biotech_etf": ("XBI", "미국 바이오테크 ETF"),
    # 소비재/유통/내수
    "us_consumer_discretionary_etf": ("XLY", "미국 경기소비재 섹터 ETF"),
    "us_consumer_staples_etf": ("XLP", "미국 필수소비재 섹터 ETF"),
    "us_retail_etf": ("XRT", "미국 리테일 ETF"),
    # 유틸리티/방산/부동산
    "us_utilities_sector_etf": ("XLU", "미국 유틸리티 섹터 ETF"),
    "us_aerospace_defense_etf": ("ITA", "미국 항공우주·방산 ETF"),
    "us_reit_etf": ("VNQ", "미국 리츠(REIT) ETF"),
}

FRED_INDICATORS = {
    "unemployment_rate": ("UNRATE", "미국 실업률", "monthly"),
    "gdp_growth": ("A191RL1Q225SBEA", "미국 국내총생산 성장률", "quarterly"),
    "cli": ("USALOLITONOSTSAM", "미국 경기선행지수", "monthly"),
    "oecd_cli": ("OECDLOLITOAASTSAM", "경제협력개발기구 경기선행지수(전체·진폭조정)", "monthly"),
    "us_policy_rate": ("FEDFUNDS", "미국 기준금리", "monthly"),
    "us_2y_rate": ("DGS2", "미국 국채 2년 수익률", "daily"),
    "us_5y_rate": ("DGS5", "미국 국채 5년 수익률", "daily"),
    "us_30y_rate": ("DGS30", "미국 국채 30년 수익률", "daily"),
    # --- 금리 스프레드/커브 (침체/사이클) ---
    "us_yield_curve_10y2y": ("T10Y2Y", "미국 장단기금리차(10년-2년)", "daily"),
    "us_yield_curve_10y3m": ("T10Y3M", "미국 장단기금리차(10년-3개월)", "daily"),
    # --- 기대인플레/실질금리(대체) ---
    "us_5y_breakeven": ("T5YIE", "미국 5년 기대인플레이션(손익분기)", "daily"),
    "us_10y_breakeven": ("T10YIE", "미국 10년 기대인플레이션(손익분기)", "daily"),
    "us_5y5y_forward_infl": ("T5YIFR", "미국 5년 후 5년 기대인플레이션", "daily"),
    # --- 크레딧/리스크 프리미엄 ---
    "us_hy_oas": ("BAMLH0A0HYM2", "미국 하이일드 신용스프레드(OAS)", "daily"),
    "us_baa_yield": ("BAA", "미국 회사채 수익률(Baa 등급)", "monthly"),
    "us_aaa_yield": ("AAA", "미국 회사채 수익률(Aaa 등급)", "monthly"),
    # --- 금융 스트레스/여건 ---
    "us_stl_fsi": ("STLFSI4", "세인트루이스 연준 금융스트레스지수", "weekly"),
    "us_chicago_nfci": ("NFCI", "시카고 연준 금융여건지수", "weekly"),
    # --- 제조업/경기(수요 사이클) ---
    "us_ism_pmi": ("NAPM", "미국 공급관리협회 제조업지수", "monthly"),
    "us_industrial_production": ("INDPRO", "미국 산업생산", "monthly"),
    "us_ip_semiconductor": ("IPG3344S", "미국 산업생산: 반도체·전자부품(3344)", "monthly"),
    "us_retail_sales": ("RSAFS", "미국 소매판매(총)", "monthly"),
    "us_durable_goods_new_orders": ("DGORDER", "미국 내구재 신규주문", "monthly"),
    # --- 섹터별 수요/활동(코스피200 업종 연동) ---
    "us_housing_starts": ("HOUST", "미국 주택착공건수(건설/건자재 수요)", "monthly"),
    "us_building_permits": ("PERMIT", "미국 주택건축허가(선행 주택수요)", "monthly"),
    "us_construction_spending": ("TTLCONS", "미국 총 건설지출", "monthly"),
    "us_total_vehicle_sales": ("TOTALSA", "미국 총 차량판매(자동차 수요)", "monthly"),
    "us_capacity_utilization": ("TCU", "미국 설비가동률(제조업 사이클)", "monthly"),
    "us_consumer_sentiment": ("UMCSENT", "미국 소비자심리지수(미시간대)", "monthly"),
    "us_business_inventories": ("BUSINV", "미국 기업재고(재고사이클)", "monthly"),
    "us_commercial_industrial_loans": ("BUSLOANS", "미국 상업·산업대출(은행 여신 사이클)", "monthly"),
}

FRED_YOY_INDICATORS = {
    "us_cpi_yoy": ("CPIAUCSL", "미국 소비자물가 상승률(전년동월 대비, 레벨→계산)", "monthly"),
    "us_core_cpi_yoy": ("CPILFESL", "미국 근원 소비자물가 상승률(전년동월 대비, 레벨→계산)", "monthly"),
    "us_pce_yoy": ("PCEPI", "미국 개인소비지출 물가 상승률(전년동월 대비, 레벨→계산)", "monthly"),
    "us_core_pce_yoy": ("PCEPILFE", "미국 근원 개인소비지출 물가 상승률(전년동월 대비, 레벨→계산)", "monthly"),
    # --- 실물/수요(레벨→YoY 계산) ---
    "us_indpro_yoy": ("INDPRO", "미국 산업생산 증가율(전년동월 대비, 레벨→계산)", "monthly"),
    "us_retail_sales_yoy": ("RSAFS", "미국 소매판매 증가율(전년동월 대비, 레벨→계산)", "monthly"),
    "us_housing_starts_yoy": ("HOUST", "미국 주택착공 증가율(전년동월 대비, 레벨→계산)", "monthly"),
    "us_construction_spending_yoy": ("TTLCONS", "미국 건설지출 증가율(전년동월 대비, 레벨→계산)", "monthly"),
    "us_total_vehicle_sales_yoy": ("TOTALSA", "미국 차량판매 증가율(전년동월 대비, 레벨→계산)", "monthly"),
    "us_business_inventories_yoy": ("BUSINV", "미국 기업재고 증가율(전년동월 대비, 레벨→계산)", "monthly"),
}

# key: (ecos_series_spec, description, frequency)
# - ecos_series_spec: "{STAT_CODE}|{CYCLE}|{ITEM_CODE1}"
BOK_INDICATORS = {
    # --- 기존 FRED 한국 지표를 BOK 섹션으로 이동 ---
    "korea_forex_reserves": ("TRESEGKRM052N", "한국 외환보유고", "monthly"),
    "korea_10y_rate": (
        "IRLTLT01KRM156N",
        "한국 10년 국채금리(경제협력개발기구 장기금리 기준)",
        "monthly",
    ),
    "korea_unemployment_rate": ("LRUNTTTTKRM156N", "한국 실업률(15세 이상, 경제협력개발기구 기준)", "monthly"),
    "korea_current_account": (
        "KORB6BLTT02STSAQ",
        "한국 경상수지(BPM6 기준)",
        "quarterly",
    ),
    "korea_policy_rate": (
        "INTDSRKRM193N",
        "한국 기준금리(대체: 할인율)",
        "monthly",
    ),
    "kr_base_rate": ("722Y001|M|0101000", "한국은행 기준금리", "monthly"),
    "kr_call_1d": ("721Y001|M|1010000", "콜금리(1일)", "monthly"),
    "kr_ktb_1y": ("817Y002|D|010190000", "국고채 1년 수익률", "daily"),
    "kr_ktb_3y": ("817Y002|D|010200000", "국고채 3년 수익률", "daily"),
    "kr_ktb_5y": ("817Y002|D|010200001", "국고채 5년 수익률", "daily"),
    "kr_ktb_10y": ("817Y002|D|010210000", "국고채 10년 수익률", "daily"),
    "kr_koribor_3m": ("817Y002|D|010150000", "코리보 3개월", "daily"),
    "kr_corp_spread_aa": ("817Y002|D|010300000", "회사채 신용스프레드(AA-)", "daily"),
    "kr_corp_spread_bbb": ("817Y002|D|010320000", "회사채 신용스프레드(BBB-)", "daily"),
    "kr_cp_rate": ("817Y002|D|010503000", "기업어음 91일 수익률", "daily"),
    "kr_usdkrw": ("731Y001|D|0000001", "원/달러 환율(기준환율)", "daily"),
    "kr_usdkrw_close1530": ("731Y003|D|0000003", "원/달러 환율(15시30분 종가)", "daily"),
    "kr_krwcny": ("731Y001|D|0000053", "원/위안 환율(기준환율)", "daily"),
    "kr_current_account": ("301Y017|M|SA000", "경상수지", "monthly"),
    "kr_goods_balance": ("301Y017|M|SA100", "상품수지", "monthly"),
    "kr_goods_exports_ca": ("301Y017|M|SA110", "상품수출(경상수지 기준)", "monthly"),
    "kr_goods_imports_ca": ("301Y017|M|SA120", "상품수입(경상수지 기준)", "monthly"),
    "kr_transport_balance": ("301Y017|M|SA2B0", "운송수지(경상수지 기준)", "monthly"),
    "kr_exports": ("901Y118|M|T002", "수출금액", "monthly"),
    "kr_imports": ("901Y118|M|T004", "수입금액", "monthly"),
    "kr_industrial_prod": ("902Y020|M|KOR", "산업생산", "monthly"),
    # --- 산업생산(업종별) ---
    "kr_ip_electronics_it": (
        "901Y032|M|I11ACQ",
        "산업생산 - 전자·IT 장비",
        "monthly",
    ),
    "kr_ip_motor_vehicles": ("901Y032|M|I11ACU", "산업생산 - 자동차", "monthly"),
    "kr_ip_basic_metals": ("901Y032|M|I11ACO", "산업생산 - 기초금속", "monthly"),
    "kr_ip_chemicals": ("901Y032|M|I11ACK", "산업생산 - 화학", "monthly"),
    "kr_ip_refined_petroleum": (
        "901Y032|M|I11ACJ",
        "산업생산 - 정유",
        "monthly",
    ),
    "kr_ip_electricity_gas": ("901Y032|M|I11AD", "산업생산 - 전기·가스", "monthly"),
    # --- 제조업 생산능력지수(업종별) ---
    "kr_mfg_capacity_semiconductor": (
        "901Y035|M|I32AO1",
        "제조업 생산능력지수 - 반도체",
        "monthly",
    ),
    "kr_mfg_capacity_autos": (
        "901Y035|M|I32AS",
        "제조업 생산능력지수 - 자동차",
        "monthly",
    ),
    "kr_mfg_capacity_shipbuilding": (
        "901Y035|M|I32AT1",
        "제조업 생산능력지수 - 조선",
        "monthly",
    ),
    "kr_mfg_capacity_steel": (
        "901Y035|M|I32AM1",
        "제조업 생산능력지수 - 철강",
        "monthly",
    ),
    "kr_mfg_capacity_chemicals": (
        "901Y035|M|I32AJ",
        "제조업 생산능력지수 - 화학",
        "monthly",
    ),
    "kr_mfg_capacity_refined_petroleum": (
        "901Y035|M|I32AI2",
        "제조업 생산능력지수 - 정유",
        "monthly",
    ),
    "kr_mfg_capacity_batteries": (
        "901Y035|M|I32AQ2",
        "제조업 생산능력지수 - 전지·축전지",
        "monthly",
    ),
    # --- 수출 업종지수(금액/물량) ---
    "kr_export_value_idx_electronics_optical": (
        "403Y001|M|309AA",
        "수출금액지수 - 컴퓨터·전자·광학",
        "monthly",
    ),
    "kr_export_value_idx_display": ("403Y001|M|3092AA", "수출금액지수 - 디스플레이", "monthly"),
    "kr_export_value_idx_semi_display_equipment": (
        "403Y001|M|31124AA",
        "수출금액지수 - 반도체·디스플레이 제조장비",
        "monthly",
    ),
    "kr_export_value_idx_autos": ("403Y001|M|3121AA", "수출금액지수 - 자동차·부품", "monthly"),
    "kr_export_value_idx_steel": ("403Y001|M|3071AA", "수출금액지수 - 기초철강제품", "monthly"),
    "kr_export_value_idx_basic_chemicals": (
        "403Y001|M|3051AA",
        "수출금액지수 - 기초화학",
        "monthly",
    ),
    "kr_export_value_idx_refined_petroleum": (
        "403Y001|M|30412AA",
        "수출금액지수 - 석유정제품",
        "monthly",
    ),
    "kr_export_volume_idx_electronics_optical": (
        "403Y002|M|309AA",
        "수출물량지수 - 컴퓨터·전자·광학",
        "monthly",
    ),
    "kr_export_volume_idx_autos": ("403Y002|M|3121AA", "수출물량지수 - 자동차·부품", "monthly"),
    "kr_export_volume_idx_steel": ("403Y002|M|3071AA", "수출물량지수 - 기초철강제품", "monthly"),
    "kr_export_volume_idx_basic_chemicals": (
        "403Y002|M|3051AA",
        "수출물량지수 - 기초화학",
        "monthly",
    ),
    "kr_export_volume_idx_refined_petroleum": (
        "403Y002|M|30412AA",
        "수출물량지수 - 석유정제품",
        "monthly",
    ),
    "kr_retail_sales": ("901Y098|M|I74I", "소매판매", "monthly"),
    "kr_retail_dept_store": ("901Y098|M|I74B", "소매판매 - 백화점", "monthly"),
    "kr_retail_hypermart": ("901Y098|M|I74C", "소매판매 - 대형마트", "monthly"),
    "kr_retail_duty_free": ("901Y098|M|I74F", "소매판매 - 면세점", "monthly"),
    "kr_retail_convenience_store": ("901Y098|M|I74J", "소매판매 - 편의점", "monthly"),
    "kr_retail_auto_fuel": ("901Y098|M|I74M", "소매판매 - 승용차·연료", "monthly"),
    "kr_retail_auto": ("901Y098|M|I74N", "소매판매 - 승용차", "monthly"),
    "kr_retail_fuel": ("901Y098|M|I74O", "소매판매 - 연료", "monthly"),
    "kr_retail_electronics_it": ("901Y098|M|I74R", "소매판매 - 가전·컴퓨터·통신기기", "monthly"),
    "kr_cpi_headline": ("901Y009|M|0", "소비자물가지수(전체)", "monthly"),
    "kr_cpi_core": ("901Y010|M|DB", "소비자물가지수(근원)", "monthly"),
    "kr_ppi": ("404Y015|M|*AA", "생산자물가지수", "monthly"),
    "kr_ppi_energy": ("404Y015|M|S310AA", "생산자물가지수 - 에너지", "monthly"),
    "kr_ppi_it": ("404Y015|M|S410AA", "생산자물가지수 - 정보기술", "monthly"),
    "kr_ppi_non_it": ("404Y015|M|S420AA", "생산자물가지수 - 비정보기술", "monthly"),
    "kr_export_price_index": ("402Y014|M|*AA", "수출물가지수", "monthly"),
    "kr_import_price_index": ("402Y015|M|*AA", "수입물가지수", "monthly"),
    "kr_import_price_mineral_fuels": (
        "402Y015|M|203AA",
        "수입물가지수 - 광물성연료·윤활유",
        "monthly",
    ),
    "kr_import_price_chemicals": ("402Y015|M|205AA", "수입물가지수 - 화학물·관련제품", "monthly"),
    "kr_import_price_materials_mfg": (
        "402Y015|M|206AA",
        "수입물가지수 - 재료별제조제품",
        "monthly",
    ),
    "kr_import_price_machinery_transport": (
        "402Y015|M|207AA",
        "수입물가지수 - 기계·운수장비",
        "monthly",
    ),
    "kr_kospi_mkt_cap": ("901Y014|M|1040000", "코스피 시가총액", "monthly"),
    # --- 건설/부동산 사이클 ---
    "kr_construction_orders_total": ("901Y020|M|I42A", "국내건설수주액 - 전체", "monthly"),
    "kr_construction_orders_building": (
        "901Y020|M|I42ABA",
        "국내건설수주액 - 건축",
        "monthly",
    ),
    "kr_construction_orders_civil_engineering": (
        "901Y020|M|I42ABB",
        "국내건설수주액 - 토목",
        "monthly",
    ),
    "kr_construction_orders_factory_storage": (
        "901Y020|M|I42ABAC",
        "국내건설수주액 - 공장·창고",
        "monthly",
    ),
    "kr_house_price": ("901Y062|M|P63A", "주택가격지수", "monthly"),
    "kr_house_price_apt": ("901Y062|M|P63AC", "주택가격지수 - 아파트", "monthly"),
    "kr_jeonse_price": ("901Y063|M|P64A", "전세가격지수", "monthly"),
    "kr_housing_activity": ("901Y074|M|I410A", "주택거래량", "monthly"),
}

BOK_YOY_INDICATORS = {
    "korea_gdp_yoy": ("NGDPRSAXDCKRQ", "한국 국내총생산 증가율(전년동월·동기 대비, 레벨→계산)", "quarterly"),
    "korea_exports_yoy": (
        "XTEXVA01KRQ667N",
        "한국 수출 증가율(전년동월·동기 대비, 레벨→계산)",
        "quarterly",
    ),
    "korea_cpi_yoy": ("CPALTT01KRM657N", "한국 소비자물가 증가율(전년동월 대비, 레벨→계산)", "monthly"),
}

__all__ = [
    "YFINANCE_INDICATORS",
    "FRED_INDICATORS",
    "FRED_YOY_INDICATORS",
    "BOK_INDICATORS",
    "BOK_YOY_INDICATORS",
]
