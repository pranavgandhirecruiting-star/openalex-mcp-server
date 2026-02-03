FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy server code
COPY openalex_server.py .

# Create non-root user for security
RUN useradd -m -s /bin/bash mcpuser && chown -R mcpuser:mcpuser /app
USER mcpuser

# Run the server
CMD ["python", "openalex_server.py"]
