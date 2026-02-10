"""
NetSync Main Application - FastAPI entry point with CORS, routes, and lifecycle management.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from app.config import settings
from app.database import connect_to_mongodb, close_mongodb_connection
from app.routes import (
    auth,
    events,
    sessions,
    tickets,
    polls,
    venues,
    badges,
    billing,
    analytics,
    networking,
    admin,
    ai,
    uploads,
    users,
    attendance,
)
from app.services.websocket_service import websocket_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle."""
    await connect_to_mongodb()
    yield
    await close_mongodb_connection()


app = FastAPI(
    title=settings.APP_NAME,
    description="AI-Powered Smart Event Management Platform",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API Routes
prefix = settings.API_V1_PREFIX
app.include_router(auth.router, prefix=prefix, tags=["Authentication"])
app.include_router(users.router, prefix=prefix, tags=["Users"])
app.include_router(events.router, prefix=prefix, tags=["Events"])
app.include_router(sessions.router, prefix=prefix, tags=["Sessions"])
app.include_router(tickets.router, prefix=prefix, tags=["Tickets"])
app.include_router(polls.router, prefix=prefix, tags=["Polls & Q&A"])
app.include_router(venues.router, prefix=prefix, tags=["Venues"])
app.include_router(badges.router, prefix=prefix, tags=["Badges"])
app.include_router(billing.router, prefix=prefix, tags=["Billing"])
app.include_router(analytics.router, prefix=prefix, tags=["Analytics"])
app.include_router(networking.router, prefix=prefix, tags=["Networking"])
app.include_router(admin.router, prefix=prefix, tags=["Admin"])
app.include_router(ai.router, prefix=prefix, tags=["AI Services"])
app.include_router(uploads.router, prefix=prefix, tags=["File Uploads"])
app.include_router(attendance.router, prefix=prefix, tags=["Face Attendance"])
app.include_router(websocket_router, prefix=prefix, tags=["WebSocket"])


@app.get("/", tags=["Health"])
async def root():
    return {
        "name": settings.APP_NAME,
        "version": "1.0.0",
        "status": "running",
        "docs": "/api/docs",
    }


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "healthy", "service": settings.APP_NAME}
