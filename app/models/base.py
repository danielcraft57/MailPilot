"""
Base SQLAlchemy partagée pour tous les modèles
"""

from sqlalchemy.ext.declarative import declarative_base

# Base unique partagée pour tous les modèles
Base = declarative_base()
