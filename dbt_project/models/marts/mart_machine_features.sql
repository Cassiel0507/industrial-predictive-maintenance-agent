select
    udi,
    product_id,
    product_type,
    air_temperature_k,
    process_temperature_k,
    rotational_speed_rpm,
    torque_nm,
    tool_wear_min,
    process_temperature_k - air_temperature_k as temperature_difference_k,
    torque_nm * rotational_speed_rpm * 2 * pi() / 60.0
        as estimated_mechanical_power_w,
    machine_failure,
    twf,
    hdf,
    pwf,
    osf,
    rnf
from {{ ref('stg_sensor_cleaned') }}
