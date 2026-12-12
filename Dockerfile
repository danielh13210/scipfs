FROM rust:trixie AS cleanfetch-build
RUN mkdir /build
COPY scp-cleanfetch/ /build
WORKDIR /build
RUN cargo build

FROM node:24-trixie AS node-setup
RUN mkdir /app
WORKDIR /app
COPY package.json .
COPY package-lock.json .
RUN npm ci

FROM debian:trixie-slim AS codebase-prep
RUN mkdir /app
WORKDIR /app
COPY . .
RUN rm -rf Dockerfile package.json package-lock.json scp-cleanfetch/ requirements.txt

FROM python:3.13-slim-trixie AS runner
RUN mkdir -p /app /app/scp-cleanfetch/target/debug/
WORKDIR /app
COPY requirements.txt .
RUN pip3 install -r requirements.txt
RUN apt-get update && apt-get install --no-install-recommends -y libfuse2t64 fuse3 ncat curl jq && apt-get clean && rm -rf /var/lib/apt/lists/*
COPY --from=node-setup /usr/local/bin/node /usr/local/bin/node
COPY --from=cleanfetch-build /build/target/debug/scp-cleanfetch ./scp-cleanfetch/target/debug/
COPY --from=node-setup /app/node_modules ./node_modules
COPY --from=codebase-prep /app .
