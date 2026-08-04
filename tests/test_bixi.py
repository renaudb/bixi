from datetime import UTC, datetime, timedelta

import pytest
from graphql_server import MockGraphQLServer

from bixi import Bixi, Ride, Station
from bixi.bixi import BixiError, BixiLoginError

RIDE_HISTORY_RESPONSE = {
    "data": {
        "config": {"rideHistory": {"enabled": True}, "comembers": {"enabled": True}},
        "member": {
            "id": "member-1",
            "rideHistory": {
                "limit": 20,
                "hasMore": False,
                "rideHistoryList": [
                    {
                        "rideId": "ride-1",
                        "startTimeMs": "1700000000000",
                        "endTimeMs": "1700000900000",
                        "price": {"amount": "2.50"},
                        "duration": "900000",
                        "startAddressStr": "Station A",
                        "endAddressStr": "Station B",
                    }
                ],
            },
        },
    }
}

SUPPLY_RESPONSE = {
    "data": {
        "supply": {
            "stations": [
                {
                    "stationId": "station-1",
                    "stationName": "Station A",
                    "location": {"lat": 45.5, "lng": -73.6},
                    "bikeDocksAvailable": 5,
                    "bikesAvailable": 3,
                    "ebikesAvailable": 2,
                    "isOffline": False,
                    "isValet": False,
                    "lastUpdatedMs": 1700000000000,
                }
            ]
        }
    }
}


class TestLogin:
    def test_success(self, monkeypatch: pytest.MonkeyPatch, mock_graphql_server: MockGraphQLServer) -> None:
        monkeypatch.setattr(Bixi, "GRAPHQL_URL", mock_graphql_server.url)
        mock_graphql_server.queue_response("LogIn", {"data": {"logIn": {"success": True, "mfaId": None}}})
        mock_graphql_server.set_response_headers({"Set-Cookie": "session=abc123; Path=/"})

        client = Bixi.login("alice", "hunter2")

        assert isinstance(client, Bixi)
        request = mock_graphql_server.requests[-1]
        assert request["variables"] == {"params": {"username": "alice", "password": "hunter2"}}

    def test_rejected(self, monkeypatch: pytest.MonkeyPatch, mock_graphql_server: MockGraphQLServer) -> None:
        monkeypatch.setattr(Bixi, "GRAPHQL_URL", mock_graphql_server.url)
        mock_graphql_server.queue_response(
            "LogIn", {"data": {"logIn": {"success": False, "error": "Invalid credentials"}}}
        )
        mock_graphql_server.set_response_headers({"Set-Cookie": "session=abc123; Path=/"})

        with pytest.raises(BixiLoginError, match="Invalid credentials"):
            Bixi.login("alice", "wrong-password")

    def test_no_cookie(self, monkeypatch: pytest.MonkeyPatch, mock_graphql_server: MockGraphQLServer) -> None:
        monkeypatch.setattr(Bixi, "GRAPHQL_URL", mock_graphql_server.url)
        mock_graphql_server.queue_response("LogIn", {"data": {"logIn": {"success": True, "mfaId": None}}})

        with pytest.raises(BixiLoginError, match="No cookie set"):
            Bixi.login("alice", "hunter2")

    def test_transport_error(self, monkeypatch: pytest.MonkeyPatch, mock_graphql_server: MockGraphQLServer) -> None:
        monkeypatch.setattr(Bixi, "GRAPHQL_URL", mock_graphql_server.url)
        mock_graphql_server.queue_response("LogIn", {"errors": [{"message": "internal error"}]})

        with pytest.raises(BixiLoginError, match="Failed to log in"):
            Bixi.login("alice", "hunter2")


class TestRides:
    def test_success(self, bixi: Bixi, mock_graphql_server: MockGraphQLServer) -> None:
        mock_graphql_server.queue_response("GetCurrentUserRides", RIDE_HISTORY_RESPONSE)

        rides = bixi.rides()

        assert rides == [
            Ride(
                id="ride-1",
                start_time=datetime.fromtimestamp(1700000000, UTC),
                end_time=datetime.fromtimestamp(1700000900, UTC),
                price=2.50,
                duration=timedelta(seconds=900),
                start_station_name="Station A",
                end_station_name="Station B",
            )
        ]

    def test_offset_is_sent_as_variable(self, bixi: Bixi, mock_graphql_server: MockGraphQLServer) -> None:
        mock_graphql_server.queue_response("GetCurrentUserRides", RIDE_HISTORY_RESPONSE)

        bixi.rides(offset=5)

        assert mock_graphql_server.requests[-1]["variables"] == {"startTimeMs": 5}

    def test_negative_offset_raises(self, bixi: Bixi) -> None:
        with pytest.raises(ValueError, match="Offset must be greater than 0"):
            bixi.rides(offset=-1)

    def test_transport_error(self, bixi: Bixi, mock_graphql_server: MockGraphQLServer) -> None:
        mock_graphql_server.queue_response("GetCurrentUserRides", {"errors": [{"message": "boom"}]})

        with pytest.raises(BixiError, match="Failed to get trips"):
            bixi.rides()


class TestStations:
    def test_success(self, bixi: Bixi, mock_graphql_server: MockGraphQLServer) -> None:
        mock_graphql_server.queue_response("GetSystemSupply", SUPPLY_RESPONSE)

        stations = bixi.stations()

        assert stations == [
            Station(
                id="station-1",
                name="Station A",
                lat=45.5,
                lng=-73.6,
                bike_docks_available=5,
                bikes_available=3,
                ebikes_available=2,
                is_offline=False,
                is_valet=False,
                last_updated_ms=1700000000000,
            )
        ]

    def test_transport_error(self, bixi: Bixi, mock_graphql_server: MockGraphQLServer) -> None:
        mock_graphql_server.queue_response("GetSystemSupply", {"errors": [{"message": "boom"}]})

        with pytest.raises(BixiError, match="Failed to get stations"):
            bixi.stations()
