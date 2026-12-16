import React from 'react';

interface StatusBadgeProps {
  status: string;
  size?: 'sm' | 'md' | 'lg';
}

const statusConfig: Record<string, { label: string; color: string }> = {
  pending: { label: 'Pending', color: 'bg-gray-100 text-gray-800' },
  uploading: { label: 'Uploading', color: 'bg-blue-100 text-blue-800' },
  uploaded: { label: 'Uploaded', color: 'bg-blue-100 text-blue-800' },
  processing: { label: 'Processing', color: 'bg-yellow-100 text-yellow-800' },
  ocr_processing: { label: 'OCR Processing', color: 'bg-purple-100 text-purple-800' },
  parsing: { label: 'Parsing', color: 'bg-indigo-100 text-indigo-800' },
  chunking: { label: 'Chunking', color: 'bg-pink-100 text-pink-800' },
  embedding: { label: 'Embedding', color: 'bg-orange-100 text-orange-800' },
  indexing: { label: 'Indexing', color: 'bg-cyan-100 text-cyan-800' },
  completed: { label: 'Completed', color: 'bg-green-100 text-green-800' },
  failed: { label: 'Failed', color: 'bg-red-100 text-red-800' },
  cancelled: { label: 'Cancelled', color: 'bg-gray-100 text-gray-800' },
};

const sizeClasses = {
  sm: 'px-2 py-0.5 text-xs',
  md: 'px-2.5 py-1 text-sm',
  lg: 'px-3 py-1.5 text-base',
};

export const StatusBadge: React.FC<StatusBadgeProps> = ({ status, size = 'md' }) => {
  const config = statusConfig[status.toLowerCase()] || {
    label: status,
    color: 'bg-gray-100 text-gray-800',
  };

  return (
    <span
      className={`
        inline-flex items-center font-medium rounded-full
        ${config.color}
        ${sizeClasses[size]}
      `}
    >
      {config.label}
    </span>
  );
};
