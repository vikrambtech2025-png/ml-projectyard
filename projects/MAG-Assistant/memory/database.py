from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, scoped_session
from memory.models import Base
from config import Config


engine = create_engine(Config.DATABASE_URL, echo=False)
SessionFactory = sessionmaker(bind=engine)
Session = scoped_session(SessionFactory)


def init_db():
    Base.metadata.create_all(engine)


def get_session():
    return Session()


def close_session():
    Session.remove()
