import os
import json
import traceback
import requests
from bs4 import BeautifulSoup
from datetime import datetime
import gspread
from google.oauth2.service_account import Credentials

# -------------------------------------------------------------
# [필수] 내 구글 시트 ID를 입력하세요.
SPREADSHEET_ID = "1POBpdHsBVmpijDzfIQy9fXg7BNJoARn-2Ku9eBHOyyQ"
# -------------------------------------------------------------

# 1. 투자자산운용사 타깃 키워드 정의
TARGETS_INVEST = {
    "해커스실전": [["해커스", "투자자산운용사", "실전동형"], ["해커스", "투자자산운용사", "모의고사"]],
    "시대패스": [["시대에듀", "PASSCODE"], ["시대에듀", "투자자산운용사", "모의고사"], ["PASSCODE", "투자자산운용사"]],
    "출제동형": [["출제동형", "투자자산운용사"], ["원큐패스", "투자자산운용사"]],
    "고시넷": [["고시넷", "투자자산운용사"]],
}

# 2. AFPK 타깃 키워드 정의 (유형별 매핑)
TARGETS_AFPK = {
    "해커스최종": [["해커스", "AFPK", "최종"], ["해커스", "AFPK", "실전모의고사"]],
    "이패스최종": [["이패스", "AFPK", "최종"], ["이패스", "AFPK", "실전모의고사"]],
    "해커스M1": [["해커스", "AFPK", "모듈1"], ["해커스", "AFPK", "핵심문제집", "1"]],
    "해커스M2": [["해커스", "AFPK", "모듈2"], ["해커스", "AFPK", "핵심문제집", "2"]],
}

def match_target(title, target_rules):
    """도서명에 키워드 규칙 그룹 중 하나라도 모두 포함되어 있는지 검사"""
    for rule in target_rules:
        if all(kw in title for kw in rule):
            return True
    return False

# 3. 예스24 베스트셀러 크롤러 (최대 100위까지 탐색)
def get_yes24_ranks(cat_no, targets):
    url = f"https://www.yes24.com/product/category/bestseller?categoryNumber={cat_no}&pageSize=100"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    ranks = {k: "-" for k in targets.keys()}
    try:
        res = requests.get(url, headers=headers, timeout=10)
        soup = BeautifulSoup(res.text, "html.parser")
        items = soup.select(".itemUnit")
        for idx, item in enumerate(items, 1):
            title_el = item.select_one(".gd_name")
            if not title_el: continue
            title = title_el.text.strip().replace(" ", "")
            for label, rules in targets.items():
                if ranks[label] == "-":
                    for rule in rules:
                        if all(kw.replace(" ", "") in title for kw in rule):
                            ranks[label] = idx
                            break
    except Exception as e:
        print(f"Yes24({cat_no}) 수집 오류: {e}")
    return ranks

# 4. 교보문고 공식 베스트셀러 API 조회 (KOR/3114 금융/수험서)
def get_kyobo_ranks(cat_id, targets):
    url = "https://product.kyobobook.co.kr/api/gw/pdt/category/best"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "Referer": "https://product.kyobobook.co.kr/"
    }
    params = {
        "page": 1,
        "per": 100,
        "saleCmdtClstCode": cat_id  # KOR/3114
    }
    ranks = {k: "-" for k in targets.keys()}
    try:
        res = requests.get(url, headers=headers, params=params, timeout=10)
        data = res.json()
        items = data.get("data", {}).get("bestSellerList", [])
        for idx, item in enumerate(items, 1):
            title = item.get("cmdtName", "").replace(" ", "")
            for label, rules in targets.items():
                if ranks[label] == "-":
                    for rule in rules:
                        if all(kw.replace(" ", "") in title for kw in rule):
                            ranks[label] = idx
                            break
    except Exception as e:
        print(f"교보문고({cat_id}) 수집 오류: {e}")
    return ranks

def run_backup():
    try:
        print("1. 구글 인증 정보 확인 중...")
        secret_key_raw = os.environ.get("GCP_SERVICE_ACCOUNT_KEY")
        creds_dict = json.loads(secret_key_raw)
        scopes = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
        creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
        client = gspread.authorize(creds)
        doc = client.open_by_key(SPREADSHEET_ID)
        print(f"-> 시트 열기 성공: {doc.title}")

        today_str = datetime.now().strftime("%m월 %d일 수집")

        # ---------------- 투운사 처리 ----------------
        print("2. 투자자산운용사 순위 수집 (교보문고 & 예스24)...")
        invest_yes24 = get_yes24_ranks("001001015017015", TARGETS_INVEST)
        invest_kyobo = get_kyobo_ranks("3114", TARGETS_INVEST)
        
        ws_invest = doc.worksheet("투운사_순위_누적")
        ws_invest.append_row([
            today_str, "자동 수집 완료",
            "-", "-", # 자사 교재 (키워드 미정의 시 - 처리)
            invest_kyobo["해커스실전"], invest_yes24["해커스실전"],
            invest_kyobo["시대패스"], invest_yes24["시대패스"],
            invest_kyobo["출제동형"], invest_yes24["출제동형"],
            invest_kyobo["고시넷"], invest_yes24["고시넷"]
        ])
        print("-> 투운사 순위 기록 완료!")

        # ---------------- AFPK 처리 ----------------
        print("3. AFPK 순위 수집 (교보문고 & 예스24)...")
        afpk_yes24 = get_yes24_ranks("001001015017034", TARGETS_AFPK)
        afpk_kyobo = get_kyobo_ranks("3114", TARGETS_AFPK)
        
        ws_afpk = doc.worksheet("AFPK_순위_누적")
        ws_afpk.append_row([
            today_str, "자동 수집 완료",
            afpk_kyobo["해커스최종"], afpk_yes24["해커스최종"],
            afpk_kyobo["이패스최종"], afpk_yes24["이패스최종"],
            afpk_kyobo["해커스M1"], afpk_yes24["해커스M1"],
            afpk_kyobo["해커스M2"], afpk_yes24["해커스M2"],
            "-", "-", # 이패스 M1/2
            "-", "-"  # 공식기본서
        ])
        print("-> AFPK 순위 기록 완료!")
        print("모든 작업이 성공적으로 완료되었습니다!")

    except Exception as e:
        print("\n[오류 발생]")
        traceback.print_exc()
        raise e

if __name__ == "__main__":
    run_backup()
