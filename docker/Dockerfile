# NOT BUILT OR TESTED: Docker was not available during development.
# Contains the robot agent, the simulated warehouse and the dashboard. Works for amd64 and arm64
# (Raspberry Pi 4/5 with a 64-bit system, Jetson).
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY backend/ backend/
COPY configs/ configs/
RUN pip install --no-cache-dir -e '.[dashboard]'
COPY --from=web /web/dist frontend/dist
RUN useradd --create-home fleet
USER fleet
CMD ["python", "-m", "backend.main", "warehouse"]
