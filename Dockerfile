FROM node:22-bookworm-slim AS source-parser
RUN npm install --prefix /opt/pubskill-parser --ignore-scripts --no-audit --no-fund typescript@5.8.3

FROM python:3.12-slim-bookworm
COPY --from=source-parser /usr/local/bin/node /usr/local/bin/node
COPY --from=source-parser /opt/pubskill-parser/node_modules/typescript/lib/typescript.js /opt/pubskill-parser/typescript.js
ENV PUBSKILL_TYPESCRIPT=/opt/pubskill-parser/typescript.js
RUN apt-get update && apt-get install -y git libatomic1 libstdc++6 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . .
RUN pip install --no-cache-dir -r requirements-operators.txt .
CMD ["python","service.py"]
