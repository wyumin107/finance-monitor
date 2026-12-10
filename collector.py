import os
import json
import traceback
import requests
from bs4 import BeautifulSoup
from datetime import datetime
import gspread
from google.oauth2.service_account import Credentials
from playwright.sync_api import sync_playwright

# -------------------------------------------------------------
# [필수] 본인의 구글 시트 ID를 입력하세요.
SPREADSHEET_ID = "1POBpdHsBVmpijDzfIQy9fXg7BNJoARn-2Ku9eBHOyyQ"
# -------------------------------------------------------------

# 1. 투자자산운용사 타깃 규칙
TARGETS_INVEST = {
    "해커스실전": ["해커스", "투자자산운용사", "실전"],
    "시대패스": ["시대", "PASSCODE"],
    "출제동형": ["출제동형", "투자자산운용사"],
    "고시넷": ["고시넷", "투자자산운용사"],
}

# 2. AFPK 타깃 규칙
TARGETS_AFPK = {
    "해커스최종": ["해커스", "AFPK", "최종"],
    "이패스최종": ["이패스", "AFPK", "최종"],
    "해커스M1": ["해커스", "AFPK", "모듈1"],
    "해커스M2": ["해커스", "AFPK", "모듈2"],
    "이패스M12": ["이패스", "AFPK", "모듈"],
    "공식기본서": ["한국재무설계협회", "재무설계"]
}

def clean_text(text):
    if not text: return ""
    return text.replace(" ", "").replace("[", "").replace("]", "").replace("+", "").lower()

# [Yes24] 베스트셀러 순위 수집
def get_yes24_ranks(cat_no, targets):
    url = f"https://www.yes24.com/product/category/bestseller?categoryNumber={cat_no}&pageSize=120"
    ranks = {k: "-" for k in targets.keys()}
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    try:
        res = requests.get(url, headers=headers, timeout=12)
        soup = BeautifulSoup(res.text, "html.parser")
        items = soup.select(".itemUnit")
        for idx, item in enumerate(items, 1):
            title_el = item.select_one(".gd_name")
            if not title_el: continue
            title = clean_text(title_el.text)
            for label, kws in targets.items():
                if ranks[label] == "-":
                    if all(clean_text(kw) in title for kw in kws):
                        ranks[label] = idx
    except Exception as e:
        print(f"Yes24 오류: {e}")
    return ranks

# [교보문고] Playwright 가상 브라우저로 KOR/3114 베스트셀러 1~100위 렌더링 후 직접 추출
def get_kyobo_browser_ranks():
    invest_ranks = {k: "-" for k in TARGETS_INVEST.keys()}
    afpk_ranks = {k: "-" for k in TARGETS_AFPK.keys()}
    
    url = "https://product.kyobobook.co.kr/category/KOR/3114#?page=1&type=all&per=100&sort=sel"
    print("교보문고 가상 브라우저 가동 중...")
    
    with sync_playwright() as p:
        # 실제 크롬 브라우저 실행
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            locale="ko-KR"
        )
        page = context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            # 책 목록이 로드될 때까지 4초간 대기
            page.wait_for_timeout(4000)
            
            # 화면에 그려진 책 제목 태그들을 전부 추출
            titles = page.locator(".prod_info .prod_name").all_inner_texts()
            print(f"-> 교보문고 화면에서 총 {len(titles)}권의 베스트셀러 도서를 읽어왔습니다.")
            
            for idx, raw_title in enumerate(titles, 1):
                t = clean_text(raw_title)
                # 투운사 매칭
                for label, kws in TARGETS_INVEST.items():
                    if invest_ranks[label] == "-":
                        if all(clean_text(kw) in t for kw in kws):
                            invest_ranks[label] = idx
                # AFPK 매칭
                for label, kws in TARGETS_AFPK.items():
                    if afpk_ranks[label] == "-":
                        if all(clean_text(kw) in t for kw in kws):
                            afpk_ranks[label] = idx
                            
        except Exception as e:
            print(f"교보문고 브라우저 수집 중 오류: {e}")
        finally:
            browser.close()
            
    return invest_ranks, afpk_ranks

def run_backup():
    try:
        print("1. 구글 시트 연결...")
        secret_key_raw = os.environ.get("GCP_SERVICE_ACCOUNT_KEY")
        creds_dict = json.loads(secret_key_raw)
        scopes = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
        creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
        client = gspread.authorize(creds)
        doc = client.open_by_key(SPREADSHEET_ID)

        today_str = datetime.now().strftime("%m월 %d일 수집")

        # 2. 교보문고 브라우저 실행하여 수집
        kyobo_invest, kyobo_afpk = get_kyobo_browser_ranks()
        print(f"교보 투운사 결과: {kyobo_invest}")
        print(f"교보 AFPK 결과: {kyobo_afpk}")

        # 3. Yes24 수집
        invest_yes24 = get_yes24_ranks("001001015017015", TARGETS_INVEST)
        afpk_yes24 = get_yes24_ranks("001001015017034", TARGETS_AFPK)

        # 4. 투운사 시트 기록
        ws_invest = doc.worksheet("투운사_순위_누적")
        ws_invest.append_row([
            today_str, "자동 수집 완료",
            "-", "-", # 자사 교재
            kyobo_invest["해커스실전"], invest_yes24["해커스실전"],
            kyobo_invest["시대패스"], invest_yes24["시대패스"],
            kyobo_invest["출제동형"], invest_yes24["출제동형"],
            kyobo_invest["고시넷"], invest_yes24["고시넷"]
        ])
        print("-> 투운사 탭 누적 완료!")

        # 5. AFPK 시트 기록
        ws_afpk = doc.worksheet("AFPK_순위_누적")
        ws_afpk.append_row([
            today_str, "자동 수집 완료",
            kyobo_afpk["해커스최종"], afpk_yes24["해커스최종"],
            kyobo_afpk["이패스최종"], afpk_yes24["이패스최종"],
            kyobo_afpk["해커스M1"], afpk_yes24["해커스M1"],
            kyobo_afpk["해커스M2"], afpk_yes24["해커스M2"],
            kyobo_afpk["이패스M12"], afpk_yes24["이패스M12"],
            kyobo_afpk["공식기본서"], afpk_yes24["공식기본서"]
        ])
        print("-> AFPK 탭 누적 완료!")
        print("모든 작업이 성공적으로 끝났습니다!")

    except Exception as e:
        traceback.print_exc()
        raise e

if __name__ == "__main__":
    run_backup()
