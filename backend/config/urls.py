from accounts import views
from django.contrib import admin
from django.urls import path
from market import views as market_views
from trading import public_views
from trading import views as trading_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/leaderboard/", public_views.Leaderboard.as_view()),
    path("api/v1/players/<str:handle>/", public_views.PlayerProfile.as_view()),
    path("api/v1/trading/<str:day>/", trading_views.TradingSnapshot.as_view()),
    path("api/v1/trading/<str:day>/fills/", trading_views.TradingFills.as_view()),
    path("api/v1/trading/<str:day>/orders/", trading_views.SubmitOrder.as_view()),
    path(
        "api/v1/trading/<str:day>/orders/<int:order_id>/cancel/",
        trading_views.CancelOrder.as_view(),
    ),
    path("api/v1/market/status/", market_views.status),
    path("api/v1/market/ticks/", market_views.ticks),
    path("api/v1/account/session/", views.SessionView.as_view()),
    path("api/v1/account/sign-in/", views.SignIn.as_view()),
    path("api/v1/account/sign-out/", views.SignOut.as_view()),
    path("api/v1/account/invite/", views.RequestInvite.as_view()),
    path("api/v1/account/join/", views.CompleteInvite.as_view()),
    path("api/v1/account/reset-request/", views.RequestReset.as_view()),
    path("api/v1/account/reset/", views.CompleteReset.as_view()),
]
