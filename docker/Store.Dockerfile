FROM python:3.13-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY docker/store-requirements.txt /tmp/requirements.txt
RUN python -m pip install --no-cache-dir -r /tmp/requirements.txt && mkdir -p /app/var && chown 10001:10001 /app/var
# Only the public assets and the required Python modules of the sibling repository.
COPY --from=techsrc /backend/main.py /backend/admin.py /backend/auth.py /backend/cart.py /backend/orders.py /backend/payments.py /backend/product_photos.py /backend/products.py /backend/sessions.py /backend/storefront.py ./backend/
COPY --from=techsrc /backend/setup_users.py /backend/setup_store.py /backend/setup_cart.py /backend/setup_orders.py /backend/setup_payments.py ./backend/
COPY --from=techsrc /backend/admin_ui/index.html /backend/admin_ui/admin.js /backend/admin_ui/admin.css ./backend/admin_ui/
COPY --from=techsrc /frontend/store/index.html /frontend/store/shop.js /frontend/store/shop.css /frontend/store/art.js ./frontend/store/
# Sample photos are optional in a clean TechStore checkout.
RUN --mount=type=bind,from=techsrc,source=/frontend/store,target=/store-src,ro \
    mkdir -p /app/frontend/store/photos && \
    for name in controller.jpg headset.jpg keyboard.jpg loq.jpg monitor.jpg mouse.jpg CREDITS.md; do \
        if [ -f "/store-src/photos/$name" ] && [ ! -L "/store-src/photos/$name" ]; then \
            cp "/store-src/photos/$name" /app/frontend/store/photos/ || exit 1; \
        fi; \
    done
COPY docker/store_database.py ./backend/database.py
COPY docker/prepare_store.py .
USER 10001:10001
CMD ["sh", "-c", "python prepare_store.py && exec python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000"]
