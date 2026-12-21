from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .forms import StyledAuthenticationForm, UserRegistrationForm, UserSettingsForm


def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        form = StyledAuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f"Welcome back, {user.first_name or user.username}!")
            next_url = request.GET.get("next") or "dashboard"
            return redirect(next_url)
        messages.error(request, "Invalid username or password. Please verify your credentials.")
    else:
        form = StyledAuthenticationForm()

    return render(request, "login.html", {"form": form})


def register_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(
                request,
                "Account created successfully! Your Smart AQI workspace is ready.",
            )
            return redirect("dashboard")
        messages.error(request, "Please correct the highlighted fields below.")
    else:
        form = UserRegistrationForm()

    return render(request, "register.html", {"form": form})


def logout_view(request):
    logout(request)
    messages.info(request, "You have been signed out safely.")
    return redirect("home")


@login_required
def settings_view(request):
    if request.method == "POST":
        form = UserSettingsForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile and alert threshold preferences saved.")
            return redirect("settings")
        messages.error(request, "Unable to save settings. Please check the form fields.")
    else:
        form = UserSettingsForm(instance=request.user)

    return render(
        request,
        "settings.html",
        {
            "form": form,
            "active_page": "settings",
        },
    )
