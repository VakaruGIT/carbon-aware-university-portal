# teacher-ui image. Build: docker build -t teacher-ui services/teacher-ui
# Node and nginx versions are pinned here and in .github/workflows/ci.yml (Node 22).

# --- stage 1: build the React app ---
FROM node:22.23.2-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# --- stage 2: static files + nginx, non-root (uid 101), port 8080 ---
FROM nginxinc/nginx-unprivileged:1.30.6-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
