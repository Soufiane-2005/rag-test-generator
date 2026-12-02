FROM node:22-alpine AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY index.html vite.config.ts tsconfig.json ./
COPY src/ ./src/

ARG VITE_RAG_API_URL=http://localhost:8100
ARG VITE_AST_API_URL=http://localhost:8000
ENV VITE_RAG_API_URL=${VITE_RAG_API_URL}
ENV VITE_AST_API_URL=${VITE_AST_API_URL}

RUN npm run build

FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80
