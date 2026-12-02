from app.features.auth.models import AccountStatus, AffiliationStatus, User
from test_auth import auth_context, login, register


def member(context, email="student@ufl.edu", *, verified=True):
    response = register(context, email=email)
    assert response.status_code == 201
    user_id = response.json()["user"]["id"]

    if verified:
        with context.session_factory() as db:
            user = db.get(User, user_id)
            user.email_verified = True
            user.account_status = AccountStatus.ACTIVE
            user.affiliation_status = AffiliationStatus.VERIFIED
            db.commit()

    login(context, email)
    return user_id


def test_send_message(auth_context):
    receiver_id = member(auth_context, email="receiver@ufl.edu")
    sender_id = member(auth_context, email="sender@ufl.edu")

    response = auth_context.client.post(
        "/api/messages/",
        json={"receiver_id": receiver_id, "content": "Hey, Go Gators!"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["sender_id"] == sender_id
    assert data["receiver_id"] == receiver_id
    assert data["content"] == "Hey, Go Gators!"
    assert data["is_read"] is False


def test_get_chat_history_marks_messages_as_read(auth_context):
    user_b = member(auth_context, email="userb@ufl.edu")
    user_a = member(auth_context, email="usera@ufl.edu")

    auth_context.client.post(
        "/api/messages/",
        json={"receiver_id": user_b, "content": "First message"},
    )
    auth_context.client.post(
        "/api/messages/",
        json={"receiver_id": user_b, "content": "Second message"},
    )

    # Log in as User B and open the chat with User A
    login(auth_context, "userb@ufl.edu")
    response = auth_context.client.get(f"/api/messages/{user_a}")

    assert response.status_code == 200
    messages = response.json()
    assert len(messages) == 2
    assert messages[0]["content"] == "First message"
    assert messages[1]["content"] == "Second message"
    assert all(msg["is_read"] is True for msg in messages)


def test_chat_history_is_private_between_participants(auth_context):
    user_b = member(auth_context, email="userb@ufl.edu")
    user_a = member(auth_context, email="usera@ufl.edu")

    auth_context.client.post(
        "/api/messages/",
        json={"receiver_id": user_b, "content": "Private message"},
    )

    # A third user should not see messages between User A and User B
    member(auth_context, email="userc@ufl.edu")
    response = auth_context.client.get(f"/api/messages/{user_a}")

    assert response.status_code == 200
    assert response.json() == []


def test_inbox_tracks_conversations_and_unread_count(auth_context):
    user_b = member(auth_context, email="userb@ufl.edu")
    user_a = member(auth_context, email="usera@ufl.edu")

    auth_context.client.post(
        "/api/messages/",
        json={"receiver_id": user_b, "content": "Hello!"},
    )
    auth_context.client.post(
        "/api/messages/",
        json={"receiver_id": user_b, "content": "Are you free to connect?"},
    )

    # Sender's inbox should show 0 unread messages
    sender_inbox = auth_context.client.get("/api/messages/inbox")
    assert sender_inbox.status_code == 200
    assert len(sender_inbox.json()) == 1
    assert sender_inbox.json()[0]["user_id"] == user_b
    assert sender_inbox.json()[0]["unread_count"] == 0

    # Receiver's inbox should show 2 unread messages and the sender's display name
    login(auth_context, "userb@ufl.edu")
    receiver_inbox = auth_context.client.get("/api/messages/inbox")
    assert receiver_inbox.status_code == 200
    inbox_items = receiver_inbox.json()
    assert len(inbox_items) == 1
    assert inbox_items[0]["user_id"] == user_a
    assert inbox_items[0]["username"]
    assert inbox_items[0]["unread_count"] == 2

    # Reading the chat history should clear the unread count to 0
    auth_context.client.get(f"/api/messages/{user_a}")
    updated_inbox = auth_context.client.get("/api/messages/inbox")
    assert updated_inbox.status_code == 200
    assert updated_inbox.json()[0]["unread_count"] == 0


def test_unverified_user_cannot_access_messages(auth_context):
    other_user = member(auth_context, email="verified@ufl.edu", verified=True)
    member(auth_context, email="unverified@ufl.edu", verified=False)

    inbox_response = auth_context.client.get("/api/messages/inbox")
    history_response = auth_context.client.get(f"/api/messages/{other_user}")
    send_response = auth_context.client.post(
        "/api/messages/",
        json={"receiver_id": other_user, "content": "Should be blocked"},
    )

    assert inbox_response.status_code == 403
    assert history_response.status_code == 403
    assert send_response.status_code == 403


def test_unauthenticated_user_cannot_access_messages(auth_context):
    response = auth_context.client.get("/api/messages/inbox")
    assert response.status_code == 401