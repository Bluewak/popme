"""같은 소식 묶기: 뉴스 검색 결과처럼 한 사건을 여러 기사가 다룰 때 제목의 고유한 낱말이 겹치는 것끼리 묶는다.
브리핑 재료(popme/material.py rss_items)가 묶음당 가장 큰 사건부터 고를 때 쓴다."""
import re


_WORD = re.compile(r"[0-9A-Za-z가-힣]+")


# 사건을 가르지 않는 일반어 — 이것만 겹쳐서는 같은 사건이 아니다 (「LG CNS 고교생 경진대회 개최」와 「카카오 경진대회 개최」)
STORY_STOP = {"ai", "개최", "성료", "진행", "출시", "공개", "발표", "대회", "참가", "모집", "참여", "선정", "시상", "인공지능"}


_JOSA = ("에서", "으로", "에게", "에", "의", "를", "을", "이", "가", "은", "는", "와", "과", "로", "도")


# 영어 제목의 기능어 (해외 뉴스 검색) — is·in·the만 겹쳐도 무관한 기사가 묶였다 (검토 #69). 두 글자 영어 낱말은 아예 안 센다
EN_STOP = {"the", "and", "for", "with", "from", "after", "before", "says", "said", "new", "how", "why", "what", "who",
           "are", "was", "were", "will", "has", "have", "had", "its", "his", "her", "their", "this", "that", "over",
           "into", "out", "about", "more", "than", "not", "but", "can", "all", "just", "now", "next", "back", "best",
           "here", "when", "where", "you", "your", "our", "get", "gets", "set", "sets", "big", "first", "last", "year"}


# 날짜·기간·횟수 낱말 — 같은 날 기사끼리 「26일」「3분기」만 겹쳐 묶였다. 「5000명」처럼 사건을 가르는 수치는 남긴다
_DATEISH = re.compile(r"\d+(일|월|년|시|분|주|차|회|기|호|세|분기|반기)?|[상하]반기|[1-4]q|q[1-4]|fy\d+|\d+h")


OTHER_TITLES = 3  # 묶인 사건 줄에 붙일 다른 제목 수


def other_titles(story):
    """묶인 기사 중 대표가 아닌 것의 제목(「 - 매체」 뺌, 다른 것만, 60자) → 「 — 다른 제목: a / b」."""
    seen, out = {_bare_title(story[0]["title"])}, []
    for r in story[1:]:
        t = _bare_title(r["title"])
        if t and t not in seen and len(out) < OTHER_TITLES:
            seen.add(t)
            out.append(t[:60])
    return f" — 다른 제목: {' / '.join(out)}" if out else ""


def _bare_title(title):
    t = title or ""
    return (t.rsplit(" - ", 1)[0] if " - " in t else t).strip()


def _title_words(title):
    t = title.rsplit(" - ", 1)[0] if " - " in title else title  # 뉴스 검색 제목 끝의 「 - 매체 이름」
    t = re.sub(r"(?<=\d),(?=\d)", "", t)  # 5,000명 → 5000명

    def bare(w):  # 「경진대회에」 → 「경진대회」 (조사 하나만)
        j = next((j for j in _JOSA if len(w) > len(j) + 1 and w.endswith(j)), "")
        return w[:len(w) - len(j)]

    def counts(w):
        if w.isascii() and w.isalpha():
            return len(w) >= 3 and w not in EN_STOP
        return len(w) >= 2 and not _DATEISH.fullmatch(w)
    return {b for b in (bare(w.lower()) for w in _WORD.findall(t)) if counts(b)}


def _same_story(a, b):
    """낱말이 2개 이상, 짧은 쪽의 40% 이상 겹치면 같은 사건. 제목만으로는 잘못 묶임과 나뉨을 함께 줄일 수 없었다
    (2차 검토: 조이면 같은 사건 12쌍 중 6쌍만 묶여, 나뉜 한 사건이 검색 자리 5개를 다 차지해 다른 사건을 밀었다).
    그래서 같은 사건을 잘 묶는 쪽으로 두고, 잘못 묶여도 숨지 않게 묶인 다른 제목을 대표 줄에 붙인다 (_other_titles)."""
    n = len(a & b)
    return n >= 2 and n >= 0.4 * min(len(a), len(b))


def stories(rows, query=""):
    """같은 사건 기사 묶기 → [[기사…]] 기사 많은 순(같으면 rows 순서). 묶음 안 기사 하나와 _same_story면 같은 사건.
    검색어(와 그것으로 시작하는 낱말)·일반어(STORY_STOP)·날짜 숫자·영어 기능어는 세지 않는다.
    묶음 낱말을 합쳐 두고 견주면 묶음이 커질수록 아무 기사나 붙었다. 틀로 쓰는 제목(실적·리콜·경기 결과)은 다른 사건끼리
    묶일 수 있다 — rss_items가 묶인 다른 제목을 함께 보여 준다."""
    q = _title_words(query)
    found = []  # [[기사마다 낱말…], [기사…]]
    for r in rows:
        # 검색어로 시작하는 낱말도 뺀다: 「카카오」 검색에서 「카카오톡」·「카카오뱅크」가 겹쳐 다른 사건이 묶였다 (검토 #69)
        w = {x for x in _title_words(r["title"] or "") - STORY_STOP if not any(x.startswith(k) for k in q)}
        for seen, members in found:
            if any(_same_story(w, x) for x in seen):
                seen.append(w)
                members.append(r)
                break
        else:
            found.append([[w], [r]])
    return [members for _, members in sorted(found, key=lambda f: -len(f[1]))]
