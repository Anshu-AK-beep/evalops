# Multi-stage: build the Vite app, then serve only the static output --
# the final image never contains node_modules, source files, or the
# TypeScript toolchain.
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm install
COPY . .
# Vite inlines env vars into the static bundle AT BUILD TIME, unlike a
# backend env var that can change at container start -- override this via
# --build-arg if self-hosting somewhere other than localhost:8000.
ARG VITE_API_URL=http://localhost:8000
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

FROM node:20-alpine
WORKDIR /app
RUN npm install -g serve
COPY --from=build /app/dist ./dist
EXPOSE 5173
CMD ["serve", "-s", "dist", "-l", "5173"]