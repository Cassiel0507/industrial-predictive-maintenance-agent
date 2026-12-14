with raw_sensor_data as (
    select * from {{ source('ai4i', 'raw_sensor_data') }}
)

select
    try_to_number(udi::varchar, 38, 0) as udi,
    product_id::varchar as product_id,
    product_type::varchar as product_type,
    try_to_double(air_temperature_k::varchar) as air_temperature_k,
    try_to_double(process_temperature_k::varchar) as process_temperature_k,
    try_to_double(rotational_speed_rpm::varchar) as rotational_speed_rpm,
    try_to_double(torque_nm::varchar) as torque_nm,
    try_to_double(tool_wear_min::varchar) as tool_wear_min,
    try_to_number(machine_failure::varchar, 1, 0) as machine_failure,
    try_to_number(twf::varchar, 1, 0) as twf,
    try_to_number(hdf::varchar, 1, 0) as hdf,
    try_to_number(pwf::varchar, 1, 0) as pwf,
    try_to_number(osf::varchar, 1, 0) as osf,
    try_to_number(rnf::varchar, 1, 0) as rnf
from raw_sensor_data
