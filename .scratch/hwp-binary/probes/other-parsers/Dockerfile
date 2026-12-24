# 후보 파서 둘(kordoc, rhwp)을 재는 이미지다(hwp-binary 설계 인터뷰, 2026-12-23). 제품의 이미지가 아니다. 다만
# 후보가 제품의 이미지에서 켜지는지도 보려고 제품과 같은 바탕(python:3.12-slim)에 올린다. 받는 것은 짓는 동안에만
# 받고, 돌릴 때는 네트워크를 끊는다(명령은 measure.mjs 머리에 있다).
#
#   docker build -t hwp-binary-parsers .scratch/hwp-binary/probes/other-parsers
#
# 잰 날 이 PC의 바탕 이미지: node:24-slim 은 sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f,
# python:3.12-slim 은 sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016.
#
# kordoc 은 필수 의존 패키지만 깐다. 그림 인식용 선택 패키지(sharp, onnxruntime-node 등)와 동반 패키지(@rhwp/core,
# puppeteer-core 등)는 빼고, 패키지가 가져온 설치 스크립트도 돌리지 않는다.
FROM node:24-slim AS kordoc
WORKDIR /opt/kordoc
RUN npm install --omit=optional --omit=peer --ignore-scripts --no-audit --no-fund kordoc@4.26.6

FROM python:3.12-slim
COPY --from=kordoc /usr/local/bin/node /usr/local/bin/node
COPY --from=kordoc /opt/kordoc /opt/kordoc
# rhwp 실행 파일은 글꼴 라이브러리 둘(libfontconfig, libfreetype)이 없으면 켜지지 않는다. 데비안 13의 패키지와 그것이
# 기대는 패키지를 하나씩 해시로 고정해 받는다(packages.debian.org 의 안내 페이지가 적은 SHA256).
ADD --checksum=sha256:7ae91ec59857cc8e375eb2bdd371a4a69daea38f7787d06d474a847867d852b1 https://deb.debian.org/debian/pool/main/f/fontconfig/libfontconfig1_2.15.0-2.3_amd64.deb /tmp/debs/
ADD --checksum=sha256:b57a449c874f2cc126a48149daa27b8d1a8935fbf1609ccfe28ca1610d00ee29 https://deb.debian.org/debian/pool/main/f/freetype/libfreetype6_2.13.3+dfsg-1+deb13u2_amd64.deb /tmp/debs/
ADD --checksum=sha256:0475c00d02660c07a15085051818625331bb502e053242106aaaa1f2ddb41225 https://deb.debian.org/debian/pool/main/f/fontconfig/fontconfig-config_2.15.0-2.3_amd64.deb /tmp/debs/
ADD --checksum=sha256:86635b3d25b3655fc11cb3ecc3af59f0bf19643b02b94f2de48bd10253cdba12 https://deb.debian.org/debian/pool/main/f/fonts-dejavu/fonts-dejavu-core_2.37-8_all.deb /tmp/debs/
ADD --checksum=sha256:3003e98a5debfdeadc7040a7f715fe9fe6fb67f68deacf6049b54e30f07fc014 https://deb.debian.org/debian/pool/main/f/fonts-dejavu/fonts-dejavu-mono_2.37-8_all.deb /tmp/debs/
ADD --checksum=sha256:feff874772cae904ae4d24e917b35664952bec4b4ae9100a4edda5a7fa746832 https://deb.debian.org/debian/pool/main/e/expat/libexpat1_2.9.0-1~deb13u1_amd64.deb /tmp/debs/
ADD --checksum=sha256:db46824c60fee46aff3cc0be3e5f736bc606cae669b1fb17516a41e8073251a9 https://deb.debian.org/debian/pool/main/b/brotli/libbrotli1_1.1.0-2+deb13u1_amd64.deb /tmp/debs/
ADD --checksum=sha256:0f8034d1c2547760430c81e8d87e5d6acd533a3493c80cf76dbecd0343b6773c https://deb.debian.org/debian/pool/main/libp/libpng1.6/libpng16-16t64_1.6.48-1+deb13u6_amd64.deb /tmp/debs/
RUN DEBIAN_FRONTEND=noninteractive dpkg -i /tmp/debs/*.deb && rm -r /tmp/debs
ADD --checksum=sha256:a926c0277572b40c977ec0721de09b45d11d2518c883bab652f7911418e41128 https://github.com/edwardkim/rhwp/releases/download/v0.9.3/rhwp-v0.9.3-linux-x86_64.tar.gz /tmp/rhwp.tar.gz
RUN mkdir -p /opt/rhwp && tar -xzf /tmp/rhwp.tar.gz -C /opt/rhwp && rm /tmp/rhwp.tar.gz
USER nobody
WORKDIR /tmp
