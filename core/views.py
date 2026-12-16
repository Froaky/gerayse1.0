from django.shortcuts import redirect, render


def public_home(request):
    """Landing publica. Si ya hay sesion, va derecho a la operacion de cajas."""
    if request.user.is_authenticated:
        # La administracion entra a Disponibilidades a la fecha; el resto, a Caja.
        if request.user.can_read_treasury():
            return redirect("treasury:inicio")
        return redirect("cashops:dashboard")
    return render(request, "core/home.html")


# config/urls.py importa core.views.home para la raiz del sitio.
home = public_home
