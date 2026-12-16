FROM python:3.12-slim-bookworm AS build
RUN apt-get update && apt-get install -y --no-install-recommends g++ && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY core/ core/
RUN g++ -std=c++20 -O3 -Wall -Wextra -pthread core/main.cpp -o /chronosq && /chronosq selftest
FROM python:3.12-slim-bookworm
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=build /chronosq /app/build/chronosq
COPY chronosq/ chronosq/
COPY web/ web/
RUN useradd --create-home appuser
USER appuser
ENV PYTHONUNBUFFERED=1
ENV PORT=8765
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8765')+'/health', timeout=3)"
CMD ["sh","-c","exec python -m uvicorn chronosq.api:app --host 0.0.0.0 --port ${PORT:-8765}"]
