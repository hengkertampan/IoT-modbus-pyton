import time
import json
import ssl
import sys
from paho.mqtt import client as mqtt_client
from paho.mqtt.enums import CallbackAPIVersion
from pymodbus.client import ModbusSerialClient
from influxdb import InfluxDBClient

# --- 1. KONFIGURASI HIVEMQ CLOUD ---
MQTT_BROKER = "43fb5c6796dd440693f33baa44223b55.s1.eu.hivemq.cloud"
MQTT_PORT = 8883
MQTT_USER = "arthur"
MQTT_PASS = "Arthur1234"
CLIENT_ID = "Gusalit_RaspberryPi_IoT"

# --- 2. KONFIGURASI MODBUS & INFLUX ---
SERIAL_PORT = '/dev/ttyUSB0'
BAUDRATE = 9600
INFLUX_HOST = '127.0.0.1'
INFLUX_DB = 'sensor_db'

# --- 3. INISIALISASI CLIENTS ---
# InfluxDB
influx_node = InfluxDBClient(host=INFLUX_HOST, port=8086, database=INFLUX_DB)

# MQTT dengan Callback API v2 & TLS
def connect_mqtt():
    def on_connect(client, userdata, flags, rc, properties=None):
        if rc == 0:
            print(" Connected to HiveMQ Cloud!")
        else:
            print(f" Failed to connect, return code {rc}")

    client = mqtt_client.Client(callback_api_version=CallbackAPIVersion.VERSION2, client_id=CLIENT_ID)
    client.username_pw_set(MQTT_USER, MQTT_PASS)
    client.tls_set(cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLSv1_2)
    client.on_connect = on_connect
    client.connect(MQTT_BROKER, MQTT_PORT)
    return client

# Modbus RTU
modbus_node = ModbusSerialClient(
    port=SERIAL_PORT,
    baudrate=BAUDRATE,
    timeout=1,
    parity='N',
    stopbits=1,
    bytesize=8
)

def read_sensors(mqtt_c):
    try:
        while True:
            # --- BACA XY-MD02 (Suhu & Kelembapan) ---
            # device_id: 2, FC: 4, Address: 1, Qty: 2
            res_xy = modbus_node.read_input_registers(address=1, count=2, device_id=2)
            if not res_xy.isError():
                data_xy = {
                    "suhu": res_xy.registers[0] / 10.0,
                    "kelembapan": res_xy.registers[1] / 10.0
                }
                # Publish ke MQTT & Influx
                mqtt_c.publish("sensor/xy_md02", json.dumps(data_xy), qos=1)
                influx_node.write_points([{"measurement": "sensor_suhu", "fields": data_xy}])
                print(f" [XY-MD02] Data Terkirim: {data_xy}")
            else:
                print(" [XY-MD02] Gagal membaca sensor.")

            time.sleep(0.5)

            # --- BACA BSK-EC-100 (EC, TDS, Temp) ---
            # device_id: 1, FC: 3, Address: 0, Qty: 2
            res_bsk = modbus_node.read_holding_registers(address=0, count=2, device_id=1)
            if not res_bsk.isError():
                ec_val = res_bsk.registers[0] / 10.0
                data_bsk = {
                    "ec": ec_val,
                    "tds": ec_val / 2.0,
                    "temperature": res_bsk.registers[1] / 10.0
                }
                # Publish ke MQTT & Influx
                mqtt_c.publish("sensor/bsk_ec100", json.dumps(data_bsk), qos=1)
                influx_node.write_points([{"measurement": "sensor_bskec100", "fields": data_bsk}])
                print(f"BSK-EC] Data Terkirim: {data_bsk}")
            else:
                print(" [BSK-EC] Gagal membaca sensor.")

            print("-" * 30)
            time.sleep(1.2) 

    except Exception as e:
        print(f" Error pada Loop: {e}")

# --- MAIN EXECUTION ---
if __name__ == "__main__":
    print(" Memulai Service IoT Gusalit...")
    
    # Cek Koneksi Modbus
    if not modbus_node.connect():
        print("CRITICAL: Tidak bisa akses /dev/ttyUSB0!")
        print("Pastikan Node-RED sudah dimatikan: 'sudo node-red-stop'")
        sys.exit(1)

    # Jalankan MQTT
    mqtt_c = connect_mqtt()
    mqtt_c.loop_start()

    try:
        read_sensors(mqtt_c)
    except KeyboardInterrupt:
        print("\n Program dihentikan oleh User.")
    finally:
        mqtt_c.loop_stop()
        modbus_node.close()
        print("Koneksi ditutup.")