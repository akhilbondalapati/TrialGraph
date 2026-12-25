from fastapi import APIRouter

from app.api.v1 import entities, graph, search, stats, trials

api_router = APIRouter()
api_router.include_router(search.router)
api_router.include_router(trials.router)
api_router.include_router(entities.router)
api_router.include_router(graph.router)
api_router.include_router(stats.router)
