# 검색 평가 보고서: public-docs

- 보고서 버전: 1.0.0
- 묶음 버전: 1.0.0, 내용 해시: `270675fede5d412ff8bc63628ec5c64580f9ff5c7838698b551a86810edbc163`
- 문서 46개, 질문 155개, 질의 310개
- 실행 시각: 2026-12-24T01:35:56.020938+00:00, 커밋: 025004b1d755013e6e2ea721582144a529fcf42f
- 잰 단계: vector, keyword, fused

## 구성

| 칸 | 값 |
|---|---|
| embedding_model | BAAI/bge-m3 |
| embedding_dimensions | 1024 |
| reranker_model | BAAI/bge-reranker-v2-m3 |
| chunking | strategy=structure_first, max_tokens=512, overlap_tokens=64 |
| search_candidates | 50 |
| tei_version | 1.9.4 |
| judge_model | claude-opus-5-5 |
| judge_prompt_version | 1 |

## 색인

| 칸 | 값 |
|---|---|
| schema_version | 1 |
| embedding_model | BAAI/bge-m3 |
| embedding_dimensions | 1024 |
| chunking_hash | 4181387325cdee16cb3a9b25c5b2c5f453f52a1088d781afe6dd61edfd1e5528 |
| tokenizer_version | kiwipiepy 0.24.1; kiwipiepy_model 0.24.0; keyword-rules 1 |
| chunks | 2193 |

## 질의 목록 `human`

| 단계 | 질의 | 적중률@1 | @3 | @5 | @10 | MRR | 재현율 | nDCG@10 | nDCG 잘림 |
|---|---|---|---|---|---|---|---|---|---|
| vector | 155 | 0.587 | 0.826 | 0.897 | 0.955 | 0.719 | 0.929 | 0.756 | 1 |
| keyword | 155 | 0.542 | 0.755 | 0.819 | 0.890 | 0.657 | 0.863 | 0.697 | 2 |
| fused | 155 | 0.581 | 0.839 | 0.916 | 0.961 | 0.725 | 0.942 | 0.767 | 1 |

## 질의 목록 `keyword`

| 단계 | 질의 | 적중률@1 | @3 | @5 | @10 | MRR | 재현율 | nDCG@10 | nDCG 잘림 |
|---|---|---|---|---|---|---|---|---|---|
| vector | 155 | 0.561 | 0.723 | 0.826 | 0.910 | 0.670 | 0.887 | 0.709 | 2 |
| keyword | 155 | 0.677 | 0.852 | 0.890 | 0.955 | 0.772 | 0.935 | 0.803 | 3 |
| fused | 155 | 0.652 | 0.858 | 0.923 | 0.955 | 0.762 | 0.939 | 0.794 | 3 |

## 유형 표지별 지표 (단계 fused)

| 질의 목록 | 표지 | 질의 | 적중률@1 | @3 | @5 | @10 | MRR | 재현율 | nDCG@10 | nDCG 잘림 |
|---|---|---|---|---|---|---|---|---|---|---|
| human | multi_document | 26 | 0.731 | 0.923 | 0.962 | 1.000 | 0.836 | 0.885 | 0.780 | 1 |
| human | no_context | 32 | 0.531 | 0.750 | 0.875 | 0.875 | 0.662 | 0.875 | 0.713 | 1 |
| human | table | 34 | 0.500 | 0.765 | 0.853 | 0.882 | 0.654 | 0.868 | 0.703 | 0 |
| keyword | multi_document | 26 | 0.846 | 0.885 | 0.962 | 0.962 | 0.881 | 0.865 | 0.806 | 2 |
| keyword | no_context | 32 | 0.750 | 0.812 | 0.844 | 0.906 | 0.798 | 0.906 | 0.813 | 2 |
| keyword | table | 34 | 0.588 | 0.824 | 0.824 | 0.912 | 0.706 | 0.897 | 0.740 | 0 |

## 필터가 붙은 질의 (단계 fused)

| 질의 목록 | 질의 | 적중률@1 | @3 | @5 | @10 | MRR | 재현율 | nDCG@10 | nDCG 잘림 | 벡터 후보가 모자란 질의 | 모자란 비율 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| human | 20 | 0.600 | 0.900 | 1.000 | 1.000 | 0.756 | 1.000 | 0.817 | 0 | 0 | 0.000 |

## 놓친 질의 13개

| 탈락 지점 | 질의 수 |
|---|---|
| no_matching_chunk | 0 |
| not_in_candidates | 0 |
| lost_in_fusion | 13 |
| lost_in_rerank | 0 |

낱말 겹침이 0인 놓친 질의: 6개

| 질의 목록 | 기대 근거 | 탈락 지점 | 낱말 겹침 |
|---|---|---|---|
| human | priv-12 | lost_in_fusion | 0.125 |
| human | open-13 | lost_in_fusion | 0.000 |
| human | cult-01 | lost_in_fusion | 0.500 |
| human | cult-19 | lost_in_fusion | 0.000 |
| human | cult-20 | lost_in_fusion | 0.000 |
| human | cult-21 | lost_in_fusion | 0.000 |
| keyword | priv-12 | lost_in_fusion | 0.143 |
| keyword | cult-01 | lost_in_fusion | 0.600 |
| keyword | cult-06 | lost_in_fusion | 0.600 |
| keyword | cult-19 | lost_in_fusion | 0.000 |
| keyword | cult-20 | lost_in_fusion | 0.000 |
| keyword | labr-26 | lost_in_fusion | 0.333 |
| keyword | radi-02 | lost_in_fusion | 0.167 |

## 사람 판정 (확인된 줄만)

| 까닭 | 수 |
|---|---|
| multi_document | 0 |
| no_context | 0 |
| other | 0 |
| table_or_figure | 0 |
| vocabulary | 0 |

## LLM 관련성 판정(참고 숫자)

| 칸 | 값 |
|---|---|
| 마지막 단계의 상위 10개 조합 | 3100 |
| 그 가운데 판정이 있는 조합 | 2106 |
| LLM이 관련 있다고 본 비율 | 0.270 |
| 기대 근거에 닿은 조각을 LLM도 관련 있다고 본 비율 | 0.994 |
| 판정 없음의 비율(분모는 조합 전체) | 0.321 |

빠진 정답 후보 239건: 기대 근거에 없는데 LLM이 관련 있다고 본 조각이다.

| 질의 목록 | 기대 근거 | 문서 | 조각 순번 |
|---|---|---|---|
| `human` | priv-01 | laws/개인정보보호법시행령.hwpx | 15 |
| `human` | priv-01 | laws/개인정보보호법시행령.hwpx | 16 |
| `human` | priv-02 | laws/약관규제법.hwpx | 1 |
| `human` | priv-04 | laws/개인정보보호법.pdf | 58 |
| `human` | priv-05 | laws/개인정보안전성확보조치기준.pdf | 8 |
| `human` | priv-07 | laws/개인정보보호법시행령.hwpx | 35 |
| `human` | priv-09 | laws/개인정보보호법시행령.hwpx | 13 |
| `human` | priv-09 | laws/개인정보보호법.pdf | 24 |
| `human` | priv-11 | laws/개인정보보호법.pdf | 22 |
| `human` | priv-13 | laws/표준개인정보보호지침.hwpx | 26 |
| `human` | priv-14 | laws/개인정보보호법.pdf | 23 |
| `human` | priv-15 | laws/표준개인정보보호지침.hwpx | 13 |
| `human` | priv-19 | reports/한국인터넷진흥원_EDPB웹스크래핑가이드라인주요내용.pdf | 0 |
| `human` | priv-19 | reports/한국인터넷진흥원_EDPB웹스크래핑가이드라인주요내용.pdf | 6 |
| `human` | priv-23 | laws/표준개인정보보호지침.hwpx | 13 |
| `human` | priv-23 | laws/표준개인정보보호지침.hwpx | 11 |
| `human` | priv-26 | reports/한국인터넷진흥원_EDPB웹스크래핑가이드라인주요내용.pdf | 0 |
| `human` | priv-26 | reports/한국인터넷진흥원_EDPB웹스크래핑가이드라인주요내용.pdf | 2 |
| `human` | open-01 | laws/정보공개법.pdf | 15 |
| `human` | open-03 | laws/정보공개법시행령.hwpx | 6 |
| `human` | open-08 | laws/공공데이터법.hwpx | 10 |
| `human` | open-08 | laws/공공데이터법시행령.pdf | 14 |
| `human` | open-09 | laws/공공데이터법.hwpx | 15 |
| `human` | open-18 | reports/해양환경공단_선박기관고장사례집.pdf | 2 |
| `human` | open-18 | reports/해양환경공단_선박기관고장사례집.pdf | 5 |
| `human` | open-22 | reports/전남광주_긴급구조전문교재.hwpx | 10 |
| `human` | open-23 | reports/전남광주_긴급구조전문교재.hwpx | 5 |
| `human` | open-24 | reports/전남광주_긴급구조전문교재.hwpx | 14 |
| `human` | open-26 | reports/전남광주_긴급구조전문교재.hwpx | 78 |
| `human` | open-26 | reports/전남광주_긴급구조전문교재.hwpx | 21 |
| `human` | cult-01 | laws/저작권법.pdf | 39 |
| `human` | cult-02 | laws/저작권법.pdf | 33 |
| `human` | cult-02 | laws/저작권법.pdf | 32 |
| `human` | cult-06 | laws/저작권법.pdf | 98 |
| `human` | cult-06 | laws/저작권법.pdf | 97 |
| `human` | cult-07 | laws/저작권법.pdf | 25 |
| `human` | cult-09 | laws/저작권법.pdf | 21 |
| `human` | cult-09 | laws/저작권법.pdf | 23 |
| `human` | cult-11 | laws/문화기본법.hwpx | 8 |
| `human` | cult-12 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 90 |
| `human` | cult-17 | laws/언론중재법.hwpx | 5 |
| `human` | cult-18 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 24 |
| `human` | cult-18 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 25 |
| `human` | cult-19 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 7 |
| `human` | cult-19 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 5 |
| `human` | cult-20 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 7 |
| `human` | cult-21 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 13 |
| `human` | cult-22 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 21 |
| `human` | cult-23 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 102 |
| `human` | cult-24 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 125 |
| `human` | cult-25 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 174 |
| `human` | cult-26 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 268 |
| `human` | labr-03 | laws/주택임대차보호법.pdf | 13 |
| `human` | labr-03 | laws/상가건물임대차보호법시행령.hwpx | 3 |
| `human` | labr-05 | laws/주택임대차보호법시행령.hwpx | 5 |
| `human` | labr-07 | laws/근로기준법.pdf | 41 |
| `human` | labr-13 | laws/근로기준법.pdf | 14 |
| `human` | labr-14 | laws/최저임금법.hwpx | 1 |
| `human` | labr-15 | laws/최저임금법시행령.pdf | 2 |
| `human` | labr-16 | laws/최저임금법시행령.pdf | 2 |
| `human` | labr-21 | laws/상가건물임대차보호법.pdf | 4 |
| `human` | labr-21 | laws/상가건물임대차보호법.pdf | 2 |
| `human` | labr-21 | laws/주택임대차보호법.pdf | 2 |
| `human` | cons-03 | laws/전자상거래소비자보호법시행령.hwpx | 18 |
| `human` | cons-04 | laws/전자상거래소비자보호법.pdf | 4 |
| `human` | cons-05 | laws/전자상거래소비자보호법.pdf | 9 |
| `human` | cons-06 | laws/전자상거래소비자보호법.pdf | 9 |
| `human` | cons-10 | laws/소비자기본법.pdf | 41 |
| `human` | cons-11 | laws/소비자기본법.pdf | 30 |
| `human` | cons-18 | laws/할부거래법.hwpx | 11 |
| `human` | cons-18 | laws/할부거래법.hwpx | 24 |
| `human` | cons-18 | laws/할부거래법.hwpx | 25 |
| `human` | cons-21 | reports/한전원자력연료_연구보고서_TOPS개발.docx | 1 |
| `human` | radi-01 | reports/국립전파연구원_기술기준정비방안마련연구.hwpx | 18 |
| `human` | radi-05 | reports/국립전파연구원_기술기준정비방안마련연구.hwpx | 61 |
| `human` | radi-09 | reports/국립전파연구원_신우주시대위성주파수확보보호.hwpx | 1 |
| `human` | radi-09 | reports/국립전파연구원_신우주시대위성주파수확보보호.hwpx | 6 |
| `human` | radi-10 | reports/국립전파연구원_신우주시대위성주파수확보보호.hwpx | 1 |
| `human` | radi-12 | reports/국립전파연구원_기술기준영향분석방법마련1차선행연구.pdf | 122 |
| `human` | radi-12 | reports/국립전파연구원_기술기준영향분석방법마련1차선행연구.pdf | 38 |
| `human` | radi-13 | reports/국립전파연구원_기술기준영향분석방법마련1차선행연구.pdf | 117 |
| `human` | radi-17 | reports/국립전파연구원_AI기반기술기준제개정업무체계개선연구.pdf | 7 |
| `human` | radi-22 | laws/전파법.pdf | 13 |
| `human` | radi-24 | laws/전파법.pdf | 19 |
| `human` | radi-25 | laws/전파법.pdf | 57 |
| `human` | radi-27 | laws/전파법시행령.hwpx | 12 |
| `human` | radi-27 | laws/전파법.pdf | 13 |
| `human` | radi-28 | reports/국립전파연구원_기술기준정비방안마련연구.hwpx | 23 |
| `keyword` | priv-01 | laws/개인정보보호법시행령.hwpx | 15 |
| `keyword` | priv-01 | laws/표준개인정보보호지침.hwpx | 8 |
| `keyword` | priv-01 | laws/개인정보보호법시행령.hwpx | 16 |
| `keyword` | priv-01 | laws/표준개인정보보호지침.hwpx | 7 |
| `keyword` | priv-03 | laws/개인정보보호법.pdf | 70 |
| `keyword` | priv-04 | laws/개인정보보호법.pdf | 58 |
| `keyword` | priv-05 | laws/개인정보안전성확보조치기준.pdf | 8 |
| `keyword` | priv-05 | laws/개인정보보호법.pdf | 24 |
| `keyword` | priv-05 | laws/표준개인정보보호지침.hwpx | 5 |
| `keyword` | priv-07 | laws/개인정보보호법시행령.hwpx | 35 |
| `keyword` | priv-13 | laws/개인정보보호법.pdf | 24 |
| `keyword` | priv-13 | laws/표준개인정보보호지침.hwpx | 26 |
| `keyword` | priv-14 | laws/개인정보보호법.pdf | 23 |
| `keyword` | priv-14 | laws/개인정보보호법시행령.hwpx | 11 |
| `keyword` | priv-15 | laws/표준개인정보보호지침.hwpx | 13 |
| `keyword` | priv-16 | laws/개인정보보호법.pdf | 46 |
| `keyword` | priv-16 | laws/개인정보보호법시행령.hwpx | 38 |
| `keyword` | priv-19 | reports/한국인터넷진흥원_EDPB웹스크래핑가이드라인주요내용.pdf | 4 |
| `keyword` | priv-20 | reports/한국인터넷진흥원_EDPB웹스크래핑가이드라인주요내용.pdf | 3 |
| `keyword` | priv-20 | reports/한국인터넷진흥원_EDPB웹스크래핑가이드라인주요내용.pdf | 6 |
| `keyword` | priv-20 | reports/한국인터넷진흥원_EDPB웹스크래핑가이드라인주요내용.pdf | 5 |
| `keyword` | priv-23 | laws/표준개인정보보호지침.hwpx | 13 |
| `keyword` | priv-24 | laws/개인정보안전성확보조치기준.pdf | 11 |
| `keyword` | priv-26 | reports/한국인터넷진흥원_EDPB웹스크래핑가이드라인주요내용.pdf | 6 |
| `keyword` | open-01 | laws/정보공개법.pdf | 15 |
| `keyword` | open-08 | laws/공공데이터법.hwpx | 10 |
| `keyword` | open-08 | laws/공공데이터법시행령.pdf | 14 |
| `keyword` | open-08 | laws/공공데이터법.hwpx | 6 |
| `keyword` | open-08 | laws/공공데이터법시행령.pdf | 15 |
| `keyword` | open-10 | laws/공공데이터법.hwpx | 9 |
| `keyword` | open-10 | laws/공공데이터법시행령.pdf | 14 |
| `keyword` | open-16 | laws/선박안전법.pdf | 70 |
| `keyword` | open-18 | reports/해양환경공단_선박기관고장사례집.pdf | 2 |
| `keyword` | open-18 | reports/해양환경공단_선박기관고장사례집.pdf | 5 |
| `keyword` | open-18 | reports/해양환경공단_선박기관고장사례집.pdf | 4 |
| `keyword` | open-20 | reports/해양환경공단_선박기관고장사례집.pdf | 7 |
| `keyword` | open-20 | reports/해양환경공단_선박기관고장사례집.pdf | 9 |
| `keyword` | open-22 | reports/전남광주_긴급구조전문교재.hwpx | 10 |
| `keyword` | open-23 | reports/전남광주_긴급구조전문교재.hwpx | 5 |
| `keyword` | open-24 | reports/전남광주_긴급구조전문교재.hwpx | 14 |
| `keyword` | open-26 | reports/전남광주_긴급구조전문교재.hwpx | 43 |
| `keyword` | open-26 | reports/전남광주_긴급구조전문교재.hwpx | 78 |
| `keyword` | cult-01 | laws/저작권법시행령.hwpx | 20 |
| `keyword` | cult-01 | laws/저작권법.pdf | 40 |
| `keyword` | cult-01 | laws/저작권법.pdf | 39 |
| `keyword` | cult-01 | laws/저작권법시행령.hwpx | 21 |
| `keyword` | cult-01 | laws/저작권법.pdf | 41 |
| `keyword` | cult-02 | laws/저작권법.pdf | 32 |
| `keyword` | cult-02 | laws/저작권법.pdf | 33 |
| `keyword` | cult-04 | laws/저작권법.pdf | 96 |
| `keyword` | cult-07 | laws/저작권법.pdf | 25 |
| `keyword` | cult-08 | laws/최저임금법시행령.pdf | 6 |
| `keyword` | cult-08 | laws/최저임금법.hwpx | 8 |
| `keyword` | cult-09 | laws/저작권법.pdf | 21 |
| `keyword` | cult-09 | laws/저작권법.pdf | 23 |
| `keyword` | cult-10 | laws/문화기본법시행령.pdf | 2 |
| `keyword` | cult-11 | laws/문화기본법.hwpx | 8 |
| `keyword` | cult-12 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 90 |
| `keyword` | cult-13 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 245 |
| `keyword` | cult-13 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 94 |
| `keyword` | cult-13 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 91 |
| `keyword` | cult-13 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 90 |
| `keyword` | cult-13 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 270 |
| `keyword` | cult-13 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 244 |
| `keyword` | cult-14 | laws/문화기본법.hwpx | 4 |
| `keyword` | cult-15 | laws/언론중재법.hwpx | 12 |
| `keyword` | cult-15 | laws/언론중재법.hwpx | 9 |
| `keyword` | cult-15 | laws/언론중재법.hwpx | 17 |
| `keyword` | cult-17 | laws/언론중재법.hwpx | 5 |
| `keyword` | cult-18 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 25 |
| `keyword` | cult-18 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 21 |
| `keyword` | cult-18 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 9 |
| `keyword` | cult-18 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 13 |
| `keyword` | cult-18 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 10 |
| `keyword` | cult-18 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 24 |
| `keyword` | cult-19 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 7 |
| `keyword` | cult-20 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 7 |
| `keyword` | cult-21 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 13 |
| `keyword` | cult-21 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 10 |
| `keyword` | cult-21 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 9 |
| `keyword` | cult-21 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 11 |
| `keyword` | cult-22 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 9 |
| `keyword` | cult-22 | reports/한국언론진흥재단_미디어이슈_코로나19정보이용및인식현황.pdf | 25 |
| `keyword` | cult-23 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 259 |
| `keyword` | cult-25 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 174 |
| `keyword` | cult-25 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 176 |
| `keyword` | cult-26 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 268 |
| `keyword` | cult-26 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 172 |
| `keyword` | cult-26 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 240 |
| `keyword` | labr-03 | laws/주택임대차보호법.pdf | 15 |
| `keyword` | labr-05 | laws/주택임대차보호법시행령.hwpx | 5 |
| `keyword` | labr-11 | laws/근로기준법.pdf | 10 |
| `keyword` | labr-12 | laws/근로기준법.pdf | 7 |
| `keyword` | labr-12 | laws/근로기준법시행령.hwpx | 7 |
| `keyword` | labr-14 | laws/최저임금법.hwpx | 1 |
| `keyword` | labr-15 | laws/최저임금법시행령.pdf | 2 |
| `keyword` | labr-18 | laws/기간제법.pdf | 5 |
| `keyword` | labr-20 | laws/주택임대차보호법.pdf | 10 |
| `keyword` | labr-21 | laws/상가건물임대차보호법.pdf | 4 |
| `keyword` | labr-21 | laws/상가건물임대차보호법.pdf | 5 |
| `keyword` | labr-21 | laws/주택임대차보호법.pdf | 5 |
| `keyword` | labr-23 | laws/주택임대차보호법.pdf | 21 |
| `keyword` | labr-24 | laws/상가건물임대차보호법.pdf | 7 |
| `keyword` | cons-02 | laws/전자상거래소비자보호법시행령.hwpx | 4 |
| `keyword` | cons-03 | laws/전자상거래소비자보호법시행령.hwpx | 18 |
| `keyword` | cons-03 | laws/전자상거래소비자보호법시행령.hwpx | 17 |
| `keyword` | cons-04 | laws/전자상거래소비자보호법.pdf | 4 |
| `keyword` | cons-05 | laws/전자상거래소비자보호법.pdf | 9 |
| `keyword` | cons-06 | laws/전자상거래소비자보호법.pdf | 9 |
| `keyword` | cons-06 | laws/전자상거래소비자보호법시행령.hwpx | 7 |
| `keyword` | cons-08 | laws/약관규제법.hwpx | 7 |
| `keyword` | cons-10 | laws/소비자기본법.pdf | 35 |
| `keyword` | cons-10 | laws/소비자기본법.pdf | 41 |
| `keyword` | cons-11 | laws/소비자기본법.pdf | 30 |
| `keyword` | cons-13 | laws/약관규제법.hwpx | 4 |
| `keyword` | cons-13 | laws/약관규제법.hwpx | 17 |
| `keyword` | cons-17 | laws/할부거래법.hwpx | 23 |
| `keyword` | cons-17 | laws/할부거래법.hwpx | 22 |
| `keyword` | cons-18 | laws/할부거래법.hwpx | 11 |
| `keyword` | cons-18 | laws/할부거래법.hwpx | 24 |
| `keyword` | cons-18 | laws/할부거래법.hwpx | 25 |
| `keyword` | cons-21 | reports/한전원자력연료_연구보고서_TOPS개발.docx | 1 |
| `keyword` | radi-01 | reports/국립전파연구원_기술기준정비방안마련연구.hwpx | 17 |
| `keyword` | radi-02 | reports/국립전파연구원_기술기준정비방안마련연구.hwpx | 59 |
| `keyword` | radi-03 | reports/국립전파연구원_기술기준영향분석방법마련1차선행연구.pdf | 13 |
| `keyword` | radi-03 | reports/국립전파연구원_기술기준영향분석방법마련1차선행연구.pdf | 14 |
| `keyword` | radi-03 | reports/국립전파연구원_기술기준영향분석방법마련1차선행연구.pdf | 55 |
| `keyword` | radi-04 | reports/국립전파연구원_기술기준정비방안마련연구.hwpx | 6 |
| `keyword` | radi-04 | reports/국립전파연구원_기술기준정비방안마련연구.hwpx | 21 |
| `keyword` | radi-05 | reports/국립전파연구원_기술기준정비방안마련연구.hwpx | 61 |
| `keyword` | radi-06 | reports/국립전파연구원_신우주시대위성주파수확보보호.hwpx | 5 |
| `keyword` | radi-09 | reports/국립전파연구원_신우주시대위성주파수확보보호.hwpx | 6 |
| `keyword` | radi-10 | reports/국립전파연구원_신우주시대위성주파수확보보호.hwpx | 1 |
| `keyword` | radi-11 | reports/국립전파연구원_기술기준영향분석방법마련1차선행연구.pdf | 120 |
| `keyword` | radi-12 | reports/한국문화예술위원회_통합문화이용권사업효과성타당성분석연구보고서.hwpx | 148 |
| `keyword` | radi-13 | reports/국립전파연구원_기술기준영향분석방법마련1차선행연구.pdf | 117 |
| `keyword` | radi-17 | reports/국립전파연구원_AI기반기술기준제개정업무체계개선연구.pdf | 7 |
| `keyword` | radi-22 | laws/전파법.pdf | 13 |
| `keyword` | radi-24 | laws/전파법.pdf | 19 |
| `keyword` | radi-25 | laws/전파법.pdf | 57 |
| `keyword` | radi-26 | laws/전파법시행령.hwpx | 14 |
| `keyword` | radi-27 | laws/전파법시행령.hwpx | 12 |
| `keyword` | radi-27 | laws/전파법.pdf | 13 |
| `keyword` | radi-27 | laws/전파법시행령.hwpx | 10 |
| `keyword` | radi-27 | laws/전파법.pdf | 12 |
| `keyword` | radi-27 | laws/전파법시행령.hwpx | 9 |
| `keyword` | radi-28 | reports/국립전파연구원_기술기준정비방안마련연구.hwpx | 25 |
| `keyword` | radi-28 | reports/국립전파연구원_기술기준정비방안마련연구.hwpx | 26 |
| `keyword` | radi-28 | reports/국립전파연구원_기술기준정비방안마련연구.hwpx | 23 |
| `keyword` | radi-28 | reports/국립전파연구원_기술기준정비방안마련연구.hwpx | 22 |
| `keyword` | radi-28 | reports/국립전파연구원_기술기준정비방안마련연구.hwpx | 29 |

## 추론 기록

| 칸 | 값 |
|---|---|
| 읽은 수 | 310 |
| 새로 계산한 수 | 0 |

| 기록 파일 | sha256 |
|---|---|
| records/chunk-embeddings.f32 | 73b16fc95ad7a36ae8c9cb0544db82fb494df656d8b903b7fdf06b6bf449f7ae |
| records/chunk-embeddings.keys | eb50fcf354f3d0acdc5e26ceb7c1f2b15ebe29e51f564c27f887db6bcc32a531 |
| records/query-embeddings.f32 | 4e5e5a49aa4a02ec6ee129e6963779d5cf01d95a6254dcd81b55d3d275d79dcc |
| records/query-embeddings.keys | 247e9f7ec8b5a33c20f0b575a20b6fe789595e1aab6b6fec94e2ee6f8953f0cf |
| records/records.json | 819b82eda09493bdb732c40e4333181137511bf0b6cdaa359e99e36e85e70190 |
