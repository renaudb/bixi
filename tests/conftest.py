from collections.abc import Iterator

import pytest
from gql import Client
from gql.client import SyncClientSession
from gql.transport.requests import RequestsHTTPTransport
from graphql_server import MockGraphQLServer

from bixi import Bixi


@pytest.fixture
def mock_graphql_server() -> Iterator[MockGraphQLServer]:
    server = MockGraphQLServer()
    yield server
    server.shutdown()


@pytest.fixture
def bixi(mock_graphql_server: MockGraphQLServer) -> Bixi:
    """A Bixi client whose session talks directly to the mock GraphQL server."""
    transport = RequestsHTTPTransport(url=mock_graphql_server.url)
    transport.connect()
    return Bixi(SyncClientSession(Client(transport=transport)))
