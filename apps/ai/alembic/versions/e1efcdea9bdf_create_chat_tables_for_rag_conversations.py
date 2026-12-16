"""Create chat tables for RAG conversations

Revision ID: e1efcdea9bdf
Revises: 
Create Date: 2026-07-13 19:14:38.185170

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'e1efcdea9bdf'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create ai_chat_sessions table
    op.create_table('ai_chat_sessions',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('organization_id', sa.String(36), nullable=False),
        sa.Column('user_id', sa.String(36), nullable=False),
        sa.Column('title', sa.String(512), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=True, server_default=sa.text('true')),
        sa.Column('message_count', sa.Integer(), nullable=True, server_default=sa.text('0')),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.Index('ai_chat_sessions_organization_id_idx', 'organization_id'),
        sa.Index('ai_chat_sessions_user_id_idx', 'user_id'),
        comment='Chat sessions for RAG conversational search'
    )
    
    # Create ai_chat_messages table
    op.create_table('ai_chat_messages',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('session_id', sa.String(36), nullable=False),
        sa.Column('organization_id', sa.String(36), nullable=False),
        sa.Column('role', sa.Enum('user', 'assistant', 'system', name='messagerole'), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('citations', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('retrieved_chunk_ids', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('model_used', sa.String(128), nullable=True),
        sa.Column('provider_used', sa.String(64), nullable=True),
        sa.Column('token_count', sa.Integer(), nullable=True),
        sa.Column('latency_ms', sa.Integer(), nullable=True),
        sa.Column('is_regenerated', sa.Boolean(), nullable=True, server_default=sa.text('false')),
        sa.Column('parent_message_id', sa.String(36), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['session_id'], ['ai_chat_sessions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.Index('ai_chat_messages_session_id_idx', 'session_id'),
        sa.Index('ai_chat_messages_organization_id_idx', 'organization_id')
    )
    
    # Create ai_search_query_logs table
    op.create_table('ai_search_query_logs',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('organization_id', sa.String(36), nullable=False),
        sa.Column('user_id', sa.String(36), nullable=False),
        sa.Column('query_text', sa.Text(), nullable=False),
        sa.Column('query_type', sa.String(32), nullable=True),
        sa.Column('intent', sa.String(64), nullable=True),
        sa.Column('filters', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('result_count', sa.Integer(), nullable=True, server_default=sa.text('0')),
        sa.Column('latency_ms', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.Index('ai_search_query_logs_organization_id_idx', 'organization_id'),
        sa.Index('ai_search_query_logs_user_id_idx', 'user_id'),
        sa.Index('ai_search_query_logs_created_at_idx', 'created_at')
    )


def downgrade() -> None:
    op.drop_table('ai_search_query_logs')
    op.drop_table('ai_chat_messages')
    op.drop_table('ai_chat_sessions')
    op.execute('DROP TYPE messagerole')
