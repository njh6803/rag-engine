# standalone-models-without-onnx-redownload: 단독 compose 시험에 준 모델 폴더에 ONNX 파일이 없어 임베딩 컨테이너가 약 2.3GB를 다시 내려받았다

**상태:** 열림
**어디로:** `tests/standalone/test_standalone_compose.py`(`RAG_STANDALONE_MODELS`를 설명하는 머리 글에 CPU 임베딩이 ONNX 파일을 쓴다는 것을 적는다)
**승인:** 자체 승인 2027-01-01, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2027-01-01-1456-align-list-names-and-drop-access-groups.md, ADR 불필요

이 PC의 Hugging Face 캐시에는 PyTorch 파일만 있었다. 첫 실행 2083초 가운데 20분쯤이 내려받기였고, ONNX를 넣은 폴더로 돌리니 607초였다.
