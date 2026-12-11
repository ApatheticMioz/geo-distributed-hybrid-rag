@echo off
setlocal
if "%~1"=="" (
    if "%NODE_A_GRPC_HOST%"=="" set NODE_A_GRPC_HOST=10.8.0.1
) else (
    set NODE_A_GRPC_HOST=%~1
)
if "%NODE_A_GRPC_PORT%"=="" set NODE_A_GRPC_PORT=50052

cd /d "D:\Work\Semester6\NLP\Project_Laptop\systems\node_b\implementation"
echo Starting Node B Gateway against Node A %NODE_A_GRPC_HOST%:%NODE_A_GRPC_PORT% ...
.venv\Scripts\python.exe -m uvicorn src.server:app --host 127.0.0.1 --port 8000
