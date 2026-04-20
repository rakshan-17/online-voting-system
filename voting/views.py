from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from .models import Candidate, Vote, VoterFace

import cv2
import numpy as np
import base64
import json
import io
from PIL import Image


# Load OpenCV's built-in face + eye detectors (no external models needed)
_face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
_eye_cascade  = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_eye.xml')


def _decode_b64_image(image_data):
    """Decode a base64 image string to a BGR numpy array (OpenCV format)."""
    if "," in image_data:
        image_data = image_data.split(",", 1)[1]
    image_bytes = base64.b64decode(image_data)
    pil_image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    # PIL is RGB, OpenCV expects BGR
    return cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)


def _extract_face_hist(img_bgr):
    """
    Detect the largest face in the image and return a normalised
    colour histogram of it (used as a lightweight fingerprint).
    Returns (histogram, face_roi_bgr) or (None, None) if no face found.
    """
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    faces = _face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))
    if len(faces) == 0:
        return None, None

    # Pick the largest detected face
    x, y, w, h = max(faces, key=lambda r: r[2] * r[3])
    face_roi = img_bgr[y:y+h, x:x+w]

    # Resize to a fixed size before computing histogram
    face_roi = cv2.resize(face_roi, (100, 100))

    # Compute a combined HSV histogram (hue + saturation channels)
    hsv = cv2.cvtColor(face_roi, cv2.COLOR_BGR2HSV)
    h_hist = cv2.calcHist([hsv], [0], None, [50], [0, 180])
    s_hist = cv2.calcHist([hsv], [1], None, [60], [0, 256])
    hist = np.concatenate([h_hist, s_hist], axis=0)
    cv2.normalize(hist, hist)
    return hist, face_roi


def _compare_hists(h1, h2):
    """Return correlation between two histograms (1.0 = identical, -1.0 = opposite)."""
    return cv2.compareHist(h1, h2, cv2.HISTCMP_CORREL)


# ── Views ────────────────────────────────────────────────────────────────────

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
    face_registered = VoterFace.objects.filter(user=request.user).exists()
    return render(request, "face_verify.html", {"face_registered": face_registered})


@login_required
def face_verify_ajax(request):
    """
    Receives a base64 webcam snapshot, compares it to the stored
    face photo using OpenCV histogram matching. No dlib / git required.
    """
    if request.method != "POST":
        return JsonResponse({"success": False, "error": "POST required."}, status=405)

    try:
        data = json.loads(request.body)
        image_data = data.get("image", "")
    except (json.JSONDecodeError, KeyError):
        return JsonResponse({"success": False, "error": "Invalid request data."})

    if not image_data:
        return JsonResponse({"success": False, "error": "No image received."})

    # Decode webcam snapshot
    try:
        frame_bgr = _decode_b64_image(image_data)
    except Exception:
        return JsonResponse({"success": False, "error": "Could not decode image. Please try again."})

    # Load registered face image
    try:
        voter_face = VoterFace.objects.get(user=request.user)
    except VoterFace.DoesNotExist:
        return JsonResponse({"success": False, "error": "No face registered for your account."})

    try:
        known_bgr = cv2.imread(voter_face.face_image.path)
        if known_bgr is None:
            raise ValueError("Could not read image file.")
    except Exception as e:
        return JsonResponse({"success": False, "error": f"Could not read registered face image: {e}"})

    # Extract face histograms
    known_hist, _ = _extract_face_hist(known_bgr)
    if known_hist is None:
        return JsonResponse({"success": False, "error": "No face found in your registered photo. Please re-register."})

    live_hist, _ = _extract_face_hist(frame_bgr)
    if live_hist is None:
        return JsonResponse({"success": False, "error": "No face detected in camera frame. Centre your face and retry."})

    # Compare — correlation > 0.55 is a match (tuned for classroom lighting)
    score = _compare_hists(known_hist, live_hist)

    THRESHOLD = 0.55
    if score >= THRESHOLD:
        request.session["face_verified"] = True
        return JsonResponse({"success": True})
    else:
        return JsonResponse({
            "success": False,
            "error": f"Face does not match (score: {score:.2f}). Ensure good lighting and retry."
        })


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
