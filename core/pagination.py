"""Paginado de listados: Anterior / Siguiente conservando los filtros.

Lo usan los listados que crecen sin tope (pagos de tesoreria, seguimiento de
cajas). Se muestra con `templates/partials/pagination.html`.
"""


def pagination_context(request, page, noun: str) -> dict | None:
    """Anterior/Siguiente conservando los filtros del GET. None con una sola pagina."""
    paginator = page.paginator
    if paginator.num_pages <= 1:
        return None

    def page_url(number: int) -> str:
        params = request.GET.copy()
        params["page"] = number
        return f"?{params.urlencode()}"

    return {
        "label": f"Pagina {page.number} de {paginator.num_pages} ({paginator.count} {noun})",
        "prev_url": page_url(page.previous_page_number()) if page.has_previous() else "",
        "next_url": page_url(page.next_page_number()) if page.has_next() else "",
    }
