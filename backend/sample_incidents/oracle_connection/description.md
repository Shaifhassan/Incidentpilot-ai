Since about 06:10 UTC the orders-api cannot create orders. Users get HTTP 500 on checkout.
The DB host db-prod-02 was patched and rebooted overnight. Attached are the orders-api log and the
output of tnsping from the app server. The database team says the instance is up.
