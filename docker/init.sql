\set ON_ERROR_STOP on
\set pulse_pw `cat /run/secrets/pulse_pw`
\set store_pw `cat /run/secrets/store_pw`
CREATE ROLE servicepulse_user LOGIN PASSWORD :'pulse_pw';
CREATE ROLE techstore_user LOGIN PASSWORD :'store_pw';
CREATE DATABASE servicepulse_db OWNER servicepulse_user;
CREATE DATABASE techstore_db OWNER techstore_user;
REVOKE CONNECT ON DATABASE servicepulse_db FROM PUBLIC;
REVOKE CONNECT ON DATABASE techstore_db FROM PUBLIC;
GRANT CONNECT ON DATABASE servicepulse_db TO servicepulse_user;
GRANT CONNECT ON DATABASE techstore_db TO techstore_user;
