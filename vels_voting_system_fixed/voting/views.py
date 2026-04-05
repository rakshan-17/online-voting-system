from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from .models import Candidate, Vote, VoterFace

import face_recognition
import numpy as np
import base64
import json
import io
from PIL import Image


def user_login(request):
    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            return redirect("face_verify")
        else:
            messages.error(request, "Invalid credentials. Please try again.")
    return render(request, "auth/login.html")


def user_logout(request):
    logout(request)
    return redirect("login")


@login_required
def face_verify(request):
    """Render the face verification page. Actual check done via AJAX."""
    face_registered = VoterFace.objects.filter(user=request.user).exists()
    return render(request, "face_verify.html", {"face_registered": face_registered})


@login_required
def face_verify_ajax(request):
    """
    Receives a base64 webcam snapshot from the browser,
    compares it against the stored face encoding, returns JSON result.
    """
    if request.method != "POST":
        return JsonResponse({"success": False, "error": "POST required."}, status=405)

    try:
        data = json.loads(request.body)
        image_data = data.get("image", "")
    except (json.JSONDecodeError, KeyError):
        return JsonResponse({"success": False, "error": "Invalid request data."})

    # Strip base64 prefix if present
    if "," in image_data:
        image_data = image_data.split(",", 1)[1]

    try:
        image_bytes = base64.b64decode(image_data)
        pil_image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        frame = np.array(pil_image)
    except Exception:
        return JsonResponse({"success": False, "error": "Could not decode image. Please try again."})

    # Load registered face
    try:
        voter_face = VoterFace.objects.get(user=request.user)
    except VoterFace.DoesNotExist:
        return JsonResponse({"success": False, "error": "No face registered for your account."})

    try:
        known_image = face_recognition.load_image_file(voter_face.face_image.path)
        known_encodings = face_recognition.face_encodings(known_image)
    except Exception as e:
        return JsonResponse({"success": False, "error": f"Could not read registered face: {e}"})

    if not known_encodings:
        return JsonResponse({"success": False, "error": "No face found in registered image. Please re-register."})

    known_encoding = known_encodings[0]

    # Detect face in snapshot
    face_locations = face_recognition.face_locations(frame)
    face_encodings = face_recognition.face_encodings(frame, face_locations)

    if not face_encodings:
        return JsonResponse({"success": False, "error": "No face detected. Centre your face in the frame."})

    # Compare with tolerance
    for face_encoding in face_encodings:
        distances = face_recognition.face_distance([known_encoding], face_encoding)
        if distances[0] <= 0.55:
            request.session["face_verified"] = True
            return JsonResponse({"success": True})

    return JsonResponse({"success": False, "error": "Face does not match. Please try again or contact admin."})


@login_required
def vote(request):
    if not request.session.get("face_verified"):
        messages.error(request, "Please complete face verification first.")
        return redirect("face_verify")

    candidates = Candidate.objects.all()
    already_voted = Vote.objects.filter(voter=request.user).exists()

    if request.method == "POST" and not already_voted:
        candidate_id = request.POST.get("candidate")
        try:
            candidate = Candidate.objects.get(id=candidate_id)
        except Candidate.DoesNotExist:
            messages.error(request, "Invalid candidate selected.")
            return redirect("vote")

        Vote.objects.create(voter=request.user, candidate=candidate)
        candidate.votes += 1
        candidate.save()
        messages.success(request, f"Your vote for {candidate.name} has been recorded!")
        return redirect("results")

    return render(request, "vote.html", {
        "candidates": candidates,
        "already_voted": already_voted,
    })


@login_required
def results(request):
    candidates = Candidate.objects.all().order_by("-votes")
    winner = candidates.first() if candidates.exists() else None
    total_votes = sum(c.votes for c in candidates)
    names = json.dumps([c.name for c in candidates])
    votes = json.dumps([c.votes for c in candidates])

    return render(request, "results.html", {
        "candidates": candidates,
        "winner": winner,
        "names": names,
        "votes": votes,
        "total_votes": total_votes,
    })
