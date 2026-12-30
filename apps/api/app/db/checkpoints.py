from langgraph.checkpoint.postgres import PostgresSaver
from . import URL

if __name__ == '__main__':
    with PostgresSaver.from_conn_string(URL.replace('postgresql+psycopg://','postgresql://')) as saver:
        saver.setup()
    print('LangGraph checkpoints ready')
