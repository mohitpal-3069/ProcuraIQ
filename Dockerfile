FROM python:3.12-slim
WORKDIR /dashboard
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
USER 10001
ENV HOME=/tmp
EXPOSE 8501
CMD ["python","-m","streamlit","run","public_app.py","--server.address=0.0.0.0","--server.headless=true","--browser.gatherUsageStats=false"]
