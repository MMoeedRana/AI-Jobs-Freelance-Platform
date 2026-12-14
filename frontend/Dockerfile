# syntax=docker/dockerfile:1.7
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-alpine AS build
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ARG API_ORIGIN=http://api:8000
ENV API_ORIGIN=$API_ORIGIN NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:22-alpine AS run
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
RUN addgroup -S nuvra && adduser -S nuvra -G nuvra
COPY --from=build --chown=nuvra:nuvra /app/.next/standalone ./
COPY --from=build --chown=nuvra:nuvra /app/.next/static ./.next/static
COPY --from=build --chown=nuvra:nuvra /app/public ./public
USER nuvra
EXPOSE 3000
CMD ["node", "server.js"]
