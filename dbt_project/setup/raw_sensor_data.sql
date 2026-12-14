-- Run manually in the intended Snowflake database and schema before ingestion.
-- No machine identifier or timestamp is fabricated.
CREATE TABLE IF NOT EXISTS INDUSTRIAL_MAINTENANCE.RAW.RAW_SENSOR_DATA (
    UDI NUMBER(38, 0),
    PRODUCT_ID VARCHAR,
    PRODUCT_TYPE VARCHAR,
    AIR_TEMPERATURE_K NUMBER(10, 3),
    PROCESS_TEMPERATURE_K NUMBER(10, 3),
    ROTATIONAL_SPEED_RPM NUMBER(12, 3),
    TORQUE_NM NUMBER(10, 3),
    TOOL_WEAR_MIN NUMBER(10, 3),
    MACHINE_FAILURE NUMBER(1, 0),
    TWF NUMBER(1, 0),
    HDF NUMBER(1, 0),
    PWF NUMBER(1, 0),
    OSF NUMBER(1, 0),
    RNF NUMBER(1, 0)
);
