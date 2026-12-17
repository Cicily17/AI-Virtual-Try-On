# 制版服务的 Linux 镜像：编译带「命令模式」补丁的 Valentina（demo/garment-cad-mcp/upstream/valentina），装上 services/cad.py 要的 Python 包。
# 构建目录是 demo/garment-cad-mcp：docker build -f cad.Dockerfile -t ordos-cad <garment-cad-mcp 目录>
# 代码和工程不打进镜像，运行时挂进来（见 cad-server.sh）。
ARG BASE=debian:trixie-slim
FROM ${BASE} AS build
ARG APT=deb.debian.org
ARG JOBS=3
ENV LANG=C.UTF-8
RUN sed -i "s/deb.debian.org/${APT}/g" /etc/apt/sources.list.d/debian.sources \
 && apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
    g++ qbs git pkgconf ca-certificates qt6-base-dev qt6-base-dev-tools qt6-l10n-tools qt6-tools-dev qt6-tools-dev-tools qt6-svg-dev qt6-5compat-dev qmake6 \
    libxerces-c-dev libicu-dev libgl1-mesa-dev poppler-utils
COPY upstream/valentina /src
WORKDIR /src
# 命令模式补丁在 Linux 的 g++ 下有一条写法警告，上游把警告当错误，这里关掉。
RUN qbs setup-toolchains /usr/bin/g++ gcc && qbs setup-qt /usr/bin/qmake6 qt6 && qbs config profiles.qt6.baseProfile gcc \
 && qbs build -p Valentina -f valentina.qbs -d /build --jobs ${JOBS} profile:qt6 config:release project.withICUCodecs:true modules.buildconfig.treatWarningsAsErrors:false
RUN qbs install -p Valentina,VPropertyExplorerLib,QMUParserLib --no-build -f valentina.qbs -d /build --install-root /out profile:qt6 config:release project.withICUCodecs:true modules.buildconfig.treatWarningsAsErrors:false

FROM ${BASE}
ARG APT=deb.debian.org
ARG PYPI=https://pypi.org/simple
RUN sed -i "s/deb.debian.org/${APT}/g" /etc/apt/sources.list.d/debian.sources \
 && apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
    python3 python3-venv libqt6widgets6 libqt6printsupport6 libqt6svg6 libqt6svgwidgets6 libqt6xml6 libqt6concurrent6 libqt6network6 libqt6opengl6 libqt6openglwidgets6 libqt6core5compat6 \
    libxerces-c3.2 libgl1 fonts-dejavu-core poppler-utils && rm -rf /var/lib/apt/lists/*
COPY --from=build /out/usr/local /usr/local
RUN ldconfig && ! ldd /usr/local/bin/valentina | grep 'not found'
RUN python3 -m venv /venv && /venv/bin/pip install -q -i ${PYPI} --trusted-host "$(echo ${PYPI} | cut -d/ -f3)" \
    "httpx>=0.28,<1" "mcp>=1.13,<2" "pydantic>=2.11,<3" "typer>=0.16,<1" "ezdxf>=1.4,<2" starlette uvicorn
COPY src /opt/garmentcad
ENV LANG=C.UTF-8 PYTHONPATH=/opt/garmentcad PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen GARMENTCAD_VALENTINA_COMMAND=/usr/local/bin/valentina
WORKDIR /app
CMD ["/venv/bin/python", "-B", "-m", "services.cad"]
