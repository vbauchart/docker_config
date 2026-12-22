FROM node:22-alpine AS builder

WORKDIR /app

RUN apk add --no-cache git && \
    git clone https://github.com/julien-nc/mcp-server-c411.git . && \
    npm ci && \
    npm run build && \
    npm prune --production

FROM node:22-alpine

WORKDIR /app

ENV NODE_ENV=production

RUN npm install -g supergateway

COPY --from=builder /app/package*.json ./
COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/build ./build

EXPOSE 8000

CMD ["supergateway", "--port", "8000", "--outputTransport", "streamableHttp", "--streamableHttpPath", "/mcp", "--healthEndpoint", "/healthz", "--stdio", "node build/index.js"]
