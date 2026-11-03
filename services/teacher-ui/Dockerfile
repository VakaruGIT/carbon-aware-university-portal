# Image of a role UI (teacher-ui, student-ui; decision 026). Build: docker build -t <ui> services/<ui>
# The Node version is pinned here and in the node job of .github/workflows/ci.yml; keep them equal.

# --- stage 1: build the React app ---
FROM node:22.23.2-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# --- stage 2: static files + nginx, non-root (uid 101), port 8080 ---
FROM nginxinc/nginx-unprivileged:1.30.6-alpine
COPY security-headers.conf /etc/nginx/security-headers.conf
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
