FROM node:22-bookworm-slim AS ui
WORKDIR /src
COPY ui/ .
ENV ONNXRUNTIME_NODE_INSTALL_CUDA=skip
RUN npm ci && npm run build && sed -i 's/<head>/<head><script>window.DML_HOSTED=true<\/script>/' studio.html
FROM python:3.11-slim
WORKDIR /app
COPY requirements-studio.txt .
RUN pip install --no-cache-dir -r requirements-studio.txt 'google-auth[requests]' itsdangerous
COPY studio/ studio/
COPY --from=ui /src/dist ui/dist
COPY --from=ui /src/studio.html ui/studio.html
CMD ["sh","-c","exec uvicorn studio.api:app --host 0.0.0.0 --port $PORT"]
