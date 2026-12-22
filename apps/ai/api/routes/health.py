"""Health check endpoints for production monitoring."""
from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
import redis
import os
from pathlib import Path

from models import engine
from utils import settings, logger
from ingestion.vectordb import chroma_client
from ingestion.embeddings import embedding_service

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
async def health_check():
    """Basic health check."""
    return {
        "status": "healthy",
        "service": "ekos-ai",
        "version": settings.app_version
    }


@router.get("/database")
async def health_check_database():
    """Database connectivity check."""
    try:
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1"))
            result.fetchone()
        
        return {
            "status": "healthy",
            "component": "postgresql",
            "url": settings.database_url.split('@')[-1] if '@' in settings.database_url else "configured"
        }
    
    except Exception as e:
        logger.error("Database health check failed", error=str(e))
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "component": "postgresql",
                "error": str(e)
            }
        )


@router.get("/redis")
async def health_check_redis():
    """Redis connectivity check."""
    try:
        r = redis.from_url(settings.redis_url, socket_connect_timeout=2)
        r.ping()
        info = r.info()
        
        return {
            "status": "healthy",
            "component": "redis",
            "version": info.get('redis_version', 'unknown'),
            "connected_clients": info.get('connected_clients', 0)
        }
    
    except Exception as e:
        logger.error("Redis health check failed", error=str(e))
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "component": "redis",
                "error": str(e)
            }
        )


@router.get("/chromadb")
async def health_check_chromadb():
    """ChromaDB connectivity check."""
    try:
        # Test connection by listing collections
        collections = chroma_client.list_collections()
        
        return {
            "status": "healthy",
            "component": "chromadb",
            "collections_count": len(collections),
            "persist_directory": settings.chroma_persist_directory
        }
    
    except Exception as e:
        logger.error("ChromaDB health check failed", error=str(e))
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "component": "chromadb",
                "error": str(e)
            }
        )


@router.get("/celery")
async def health_check_celery():
    """Celery worker connectivity check."""
    try:
        from workers.celery_app import celery_app
        
        # Inspect active workers
        inspect = celery_app.control.inspect(timeout=2.0)
        stats = inspect.stats()
        active = inspect.active()
        
        if stats:
            worker_count = len(stats)
            active_tasks = sum(len(tasks) for tasks in (active or {}).values())
            
            return {
                "status": "healthy",
                "component": "celery",
                "workers": worker_count,
                "active_tasks": active_tasks,
                "broker": settings.celery_broker_url.split('@')[-1] if '@' in settings.celery_broker_url else "configured"
            }
        else:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={
                    "status": "unhealthy",
                    "component": "celery",
                    "error": "No workers available"
                }
            )
    
    except Exception as e:
        logger.error("Celery health check failed", error=str(e))
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "component": "celery",
                "error": str(e)
            }
        )


@router.get("/storage")
async def health_check_storage():
    """Storage connectivity and space check."""
    try:
        storage_path = Path(settings.storage_path)
        
        # Check if storage path exists
        if not storage_path.exists():
            storage_path.mkdir(parents=True, exist_ok=True)
        
        # Check write permissions
        test_file = storage_path / ".health_check"
        test_file.write_text("test")
        test_file.unlink()
        
        # Get disk usage
        import shutil
        total, used, free = shutil.disk_usage(storage_path)
        
        return {
            "status": "healthy",
            "component": "storage",
            "type": settings.storage_type,
            "path": str(storage_path),
            "total_gb": round(total / (1024**3), 2),
            "used_gb": round(used / (1024**3), 2),
            "free_gb": round(free / (1024**3), 2),
            "usage_percent": round((used / total) * 100, 1)
        }
    
    except Exception as e:
        logger.error("Storage health check failed", error=str(e))
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "component": "storage",
                "error": str(e)
            }
        )


@router.get("/embeddings")
async def health_check_embeddings():
    """Embedding service health check."""
    try:
        # Test embedding generation
        test_text = "Health check test sentence"
        embedding = embedding_service.generate_embedding(test_text, use_cache=False)
        
        # Get model info
        info = embedding_service.get_model_info()
        
        return {
            "status": "healthy",
            "component": "embeddings",
            "model": info['model_name'],
            "dimension": info['dimension'],
            "device": info['device'],
            "cache_hit_rate": info['cache_stats']['hit_rate']
        }
    
    except Exception as e:
        logger.error("Embeddings health check failed", error=str(e))
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "component": "embeddings",
                "error": str(e)
            }
        )


@router.get("/all")
async def health_check_all():
    """Comprehensive health check for all components."""
    checks = {}
    overall_healthy = True
    
    # Database
    try:
        db_check = await health_check_database()
        checks['database'] = db_check if isinstance(db_check, dict) else db_check.body.decode()
        if isinstance(db_check, JSONResponse):
            overall_healthy = False
    except Exception as e:
        checks['database'] = {"status": "unhealthy", "error": str(e)}
        overall_healthy = False
    
    # Redis
    try:
        redis_check = await health_check_redis()
        checks['redis'] = redis_check if isinstance(redis_check, dict) else redis_check.body.decode()
        if isinstance(redis_check, JSONResponse):
            overall_healthy = False
    except Exception as e:
        checks['redis'] = {"status": "unhealthy", "error": str(e)}
        overall_healthy = False
    
    # ChromaDB
    try:
        chroma_check = await health_check_chromadb()
        checks['chromadb'] = chroma_check if isinstance(chroma_check, dict) else chroma_check.body.decode()
        if isinstance(chroma_check, JSONResponse):
            overall_healthy = False
    except Exception as e:
        checks['chromadb'] = {"status": "unhealthy", "error": str(e)}
        overall_healthy = False
    
    # Storage
    try:
        storage_check = await health_check_storage()
        checks['storage'] = storage_check if isinstance(storage_check, dict) else storage_check.body.decode()
        if isinstance(storage_check, JSONResponse):
            overall_healthy = False
    except Exception as e:
        checks['storage'] = {"status": "unhealthy", "error": str(e)}
        overall_healthy = False
    
    # Embeddings
    try:
        embeddings_check = await health_check_embeddings()
        checks['embeddings'] = embeddings_check if isinstance(embeddings_check, dict) else embeddings_check.body.decode()
        if isinstance(embeddings_check, JSONResponse):
            overall_healthy = False
    except Exception as e:
        checks['embeddings'] = {"status": "unhealthy", "error": str(e)}
        overall_healthy = False
    
    # Celery (optional - may not be running in dev)
    try:
        celery_check = await health_check_celery()
        checks['celery'] = celery_check if isinstance(celery_check, dict) else celery_check.body.decode()
        # Don't mark as unhealthy if celery is down in dev
    except Exception as e:
        checks['celery'] = {"status": "unknown", "error": str(e)}
    
    return {
        "status": "healthy" if overall_healthy else "degraded",
        "service": "ekos-ai",
        "components": checks,
        "timestamp": str(logger._context.get('timestamp', ''))
    }
