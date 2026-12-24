# 제품의 작업자 이미지에 rhwp만 더한 이미지다(hwp-binary 설계 인터뷰, 2026-12-23). `pair_run.py`를 돌리는 데 쓰고, 이미지가
# 얼마나 커지는지도 본다. 제품의 이미지가 아니다. 새로 받는 것은 없다. rhwp와 글꼴 라이브러리는 같은 폴더의
# `Dockerfile`로 만든 이미지에서 옮긴다.
#
#   docker build -t hwp-binary-pair -f .scratch/hwp-binary/probes/other-parsers/pair.Dockerfile \
#     .scratch/hwp-binary/probes/other-parsers
#
# 잰 날의 작업자 이미지는 CI가 짓는 것과 같은 방법으로 이 PC에서 지은 `rag-engine-ci/rag-engine-worker:ci`다. 크기는
# 525,707,495바이트에서 610,088,411바이트로 84,380,916바이트 늘었다(`docker image inspect`의 Size).
FROM rag-engine-ci/rag-engine-worker:ci
COPY --from=hwp-binary-parsers /opt/rhwp /opt/rhwp
COPY --from=hwp-binary-parsers /etc/fonts /etc/fonts
COPY --from=hwp-binary-parsers /usr/share/fonts /usr/share/fonts
COPY --from=hwp-binary-parsers /usr/lib/x86_64-linux-gnu/libfontconfig.so.1 \
  /usr/lib/x86_64-linux-gnu/libfreetype.so.6 /usr/lib/x86_64-linux-gnu/libexpat.so.1 \
  /usr/lib/x86_64-linux-gnu/libbrotlidec.so.1 /usr/lib/x86_64-linux-gnu/libbrotlicommon.so.1 \
  /usr/lib/x86_64-linux-gnu/libpng16.so.16 /usr/lib/x86_64-linux-gnu/
