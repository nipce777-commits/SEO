from seo_bot.db import engine
from seo_bot.models import Base

if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    print("PostgreSQL tables created successfully.")
