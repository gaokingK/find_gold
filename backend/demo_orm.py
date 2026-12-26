from sqlalchemy import create_engine, Column, Integer, String, Date
from sqlalchemy.orm import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import date

engine = create_engine('sqlite:///:memory:', echo=True)
Base = declarative_base()


# primary_key = True本身就隐含唯一+非空
class Blogger(Base):
    __tablename__ = 'bloggers'
    id = Column(Integer, primary_key=True)
    # unique的作用就是禁止重名，保证整张表的name列不出现重复值。
    name = Column(String(100), unique=True, nullable=False)
    sector = Column(String(50), nullable=False)
    observe_start_date = Column(Date, nullable=False)


Base.metadata.create_all(engine)

DBsession = sessionmaker(bind=engine)

session = DBsession()
new_user = Blogger(name='Alice', sector="blogger", observe_start_date=date(2026, 12, 25))
session.add(new_user)
session.commit()

blogger_user = session.query(Blogger).filter(Blogger.name=='Alice').one()
result = session.get(Blogger, 1)
print(result.id)

new_user1 = Blogger(name='Mandy', sector='blogger', observe_start_date=date(2026, 12, 11))
session.add(new_user1)
session.commit()

blogger_user1 = session.query(Blogger).filter(Blogger.name=='Mandy').one()
print('type:', type(blogger_user1))
print('name:', blogger_user1.name)
result1 = session.get(Blogger, 2)
print(result1)

result1.observe_start_date = date(2025, 12, 13)
session.commit()

session.delete(result)
session.commit()






