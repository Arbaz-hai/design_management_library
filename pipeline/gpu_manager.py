import gc
import os
import torch


def get_device():
    if torch.cuda.is_available():
        device_name = torch.cuda.get_device_name(0)
        total_memory_gb = round(torch.cuda.get_device_properties(0).total_memory / 1024 ** 3, 2)
        print("gpu found              :", device_name)
        print("total gpu memory gb    :", total_memory_gb)
        free_memory_gb = round(
            (torch.cuda.get_device_properties(0).total_memory - torch.cuda.memory_allocated(0)) / 1024 ** 3, 2
        )
        print("free gpu memory gb     :", free_memory_gb)
        if free_memory_gb < 1.0:
            print("gpu memory too low switching to cpu")
            return "cpu"
        return "cuda"
    else:
        print("no gpu found running on cpu")
        return "cpu"


def clear_memory(device):
    if device == "cuda" and os.getenv("AGGRESSIVE_CUDA_CLEANUP") == "1":
        gc.collect()
        torch.cuda.empty_cache()
        torch.cuda.ipc_collect()


def print_memory_status(device):
    if device == "cuda":
        used_mb = round(torch.cuda.memory_allocated() / 1024 ** 2, 2)
        reserved_mb = round(torch.cuda.memory_reserved() / 1024 ** 2, 2)
        total_mb = round(torch.cuda.get_device_properties(0).total_memory / 1024 ** 2, 2)
        free_mb = round(total_mb - reserved_mb, 2)
        print("gpu memory used mb     :", used_mb)
        print("gpu memory reserved mb :", reserved_mb)
        print("gpu memory free mb     :", free_mb)
        print("gpu memory total mb    :", total_mb)
    else:
        print("running on cpu no gpu memory to report")


def get_memory_summary(device):
    if device == "cuda":
        used_mb = round(torch.cuda.memory_allocated() / 1024 ** 2, 2)
        total_mb = round(torch.cuda.get_device_properties(0).total_memory / 1024 ** 2, 2)
        percent = round((used_mb / total_mb) * 100, 1)
        return "gpu " + str(used_mb) + "mb used of " + str(total_mb) + "mb " + str(percent) + " percent"
    else:
        return "cpu mode"
