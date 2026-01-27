import subprocess
import os
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def vpn_up(config_name, wg_dir):
    path = f"{wg_dir}/{config_name}"
    try:
        subprocess.run(["sudo", "wg-quick", "up", path], check=True, capture_output=True)
        return config_name
    except subprocess.CalledProcessError as e:
        logger.error(f"Failed to connect to {config_name}: {e.stderr.decode()}")
        return False

def vpn_up_with_retry(config_name, wg_dir, fallback=True):
    path = f"{wg_dir}/{config_name}"
    try:
        subprocess.run(["sudo", "wg-quick", "up", path], check=True, capture_output=True)
        return config_name
    except subprocess.CalledProcessError as e:
        logger.warning(f"Failed to connect to {config_name}: {e.stderr.decode()}")
        if fallback:
            configs = [f for f in os.listdir(wg_dir) if f.endswith('.conf') and f != config_name]
            for conf in configs:
                try:
                    subprocess.run(["sudo", "wg-quick", "up", f"{wg_dir}/{conf}"], check=True, capture_output=True)
                    logger.info(f"Fell back to {conf}")
                    return conf
                except subprocess.CalledProcessError as e:
                    logger.warning(f"Fallback {conf} also failed: {e.stderr.decode()}")
                    continue
        return None

def vpn_down(wg_dir):
    configs = [f for f in os.listdir(wg_dir) if f.endswith('.conf')]
    for conf in configs:
        try:
            result = subprocess.run(["sudo", "wg-quick", "down", f"{wg_dir}/{conf}"], capture_output=True)
            if result.returncode == 0:
                return conf
        except subprocess.SubprocessError as e:
            logger.warning(f"Error disconnecting {conf}: {e}")
            continue
    return None

def vpn_down_all():
    """Force down all WireGuard interfaces"""
    result = subprocess.run(["sudo", "wg", "show", "interfaces"], capture_output=True, text=True)
    interfaces = result.stdout.strip().split()
    for iface in interfaces:
        subprocess.run(["sudo", "ifconfig", iface, "destroy"], capture_output=True)
    subprocess.run(["sudo", "rm", "-f", "/var/run/wireguard/*.sock"], capture_output=True)
    subprocess.run(["sudo", "rm", "-f", "/var/run/wireguard/*.name"], capture_output=True)
    return len(interfaces)