# syntax=docker/dockerfile:1.7
# HealthLens AI frontend — multi-stage build producing a minimal Next.js standalone server.
#
#   docker build -t healthlens-frontend --build-arg API_URL=http://api:8000 .
#   docker run -p 3000:3000 healthlens-frontend
#
# API_URL is compiled into the rewrite rules at build time (Next.js routes manifest), so it
# must be supplied as a build argument. next/font downloads Inter / Noto Sans Devanagari
# during the build, so the build stage needs network access.

ARG NODE_VERSION=20.20.0

# ---- 1. dependencies ------------------------------------------------------------------
FROM node:${NODE_VERSION}-alpine AS deps
WORKDIR /app
RUN apk add --no-cache libc6-compat
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

# ---- 2. build -------------------------------------------------------------------------
FROM node:${NODE_VERSION}-alpine AS builder
WORKDIR /app
ARG API_URL=http://api:8000
ARG NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY=
ENV API_URL=${API_URL} \
    NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY=${NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY} \
    NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

# ---- 3. runtime -----------------------------------------------------------------------
FROM node:${NODE_VERSION}-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0
RUN addgroup -S -g 1001 nodejs && adduser -S -u 1001 -G nodejs nextjs
COPY --from=builder --chown=nextjs:nodejs /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static
USER nextjs
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD wget -qO- http://127.0.0.1:3000/ >/dev/null || exit 1
CMD ["node", "server.js"]
