"""GPU detection and device selection utilities."""
import torch
from typing import Tuple
from utils import logger


class GPUDetector:
    """Detects and manages GPU/CPU device selection."""
    
    def __init__(self):
        """Initialize GPU detector."""
        self.has_cuda = torch.cuda.is_available()
        self.has_mps = hasattr(torch.backends, 'mps') and torch.backends.mps.is_available()
        self.device = self._select_device()
        self.device_name = self._get_device_name()
        
        logger.info("GPU detector initialized",
                   has_cuda=self.has_cuda,
                   has_mps=self.has_mps,
                   device=str(self.device),
                   device_name=self.device_name)
    
    def _select_device(self) -> torch.device:
        """
        Select best available device.
        
        Returns:
            torch.device (cuda, mps, or cpu)
        """
        if self.has_cuda:
            return torch.device('cuda')
        elif self.has_mps:
            return torch.device('mps')
        else:
            return torch.device('cpu')
    
    def _get_device_name(self) -> str:
        """Get human-readable device name."""
        if self.has_cuda:
            try:
                return torch.cuda.get_device_name(0)
            except:
                return "CUDA GPU"
        elif self.has_mps:
            return "Apple MPS"
        else:
            return "CPU"
    
    def get_device(self) -> torch.device:
        """
        Get selected device.
        
        Returns:
            torch.device
        """
        return self.device
    
    def get_device_info(self) -> dict:
        """
        Get detailed device information.
        
        Returns:
            Dictionary with device details
        """
        info = {
            'device': str(self.device),
            'device_name': self.device_name,
            'has_cuda': self.has_cuda,
            'has_mps': self.has_mps,
            'device_type': self.device.type
        }
        
        if self.has_cuda:
            info['cuda_version'] = torch.version.cuda
            info['cuda_device_count'] = torch.cuda.device_count()
            info['cuda_current_device'] = torch.cuda.current_device()
            
            try:
                info['cuda_memory_allocated'] = torch.cuda.memory_allocated(0)
                info['cuda_memory_reserved'] = torch.cuda.memory_reserved(0)
                info['cuda_max_memory_allocated'] = torch.cuda.max_memory_allocated(0)
            except:
                pass
        
        return info
    
    def clear_cache(self):
        """Clear GPU cache if available."""
        if self.has_cuda:
            torch.cuda.empty_cache()
            logger.info("CUDA cache cleared")
        elif self.has_mps:
            try:
                torch.mps.empty_cache()
                logger.info("MPS cache cleared")
            except:
                pass


# Global instance
gpu_detector = GPUDetector()
