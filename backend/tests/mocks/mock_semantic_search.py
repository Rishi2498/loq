class MockSemanticSearch:

    def search(self, query, top_k=5):
        return []

    def index(self, *args, **kwargs):
        pass

    def add_documents(self, *args, **kwargs):
        pass