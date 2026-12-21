"""create foundation schema

Revision ID: 0001
"""

from alembic import op
import sqlalchemy as sa


revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'restaurants',
        sa.Column('id', sa.String(length=4), nullable=False),
        sa.Column('name', sa.String(length=160), nullable=False),
        sa.Column('city', sa.String(length=80), nullable=False),
        sa.Column('cuisine', sa.String(length=80), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('lat', sa.Double(), nullable=False),
        sa.Column('lng', sa.Double(), nullable=False),
        sa.Column('rating', sa.Double(), nullable=False),
        sa.Column('open_hours', sa.String(length=11), nullable=False),
        sa.Column('is_open', sa.Boolean(), nullable=False),
        sa.Column('price_band', sa.Integer(), nullable=False),
        sa.CheckConstraint('lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180', name=op.f('ck_restaurants_coordinates')),
        sa.CheckConstraint('price_band BETWEEN 1 AND 4', name=op.f('ck_restaurants_price_band')),
        sa.CheckConstraint('rating BETWEEN 0 AND 5', name=op.f('ck_restaurants_rating')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_restaurants'))
    )
    with op.batch_alter_table('restaurants', schema=None) as batch_op:
        batch_op.create_index('ix_restaurants_city_cuisine', ['city', 'cuisine'], unique=False)

    op.create_table(
        'users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('email', sa.String(length=320), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
        sa.UniqueConstraint('email', name=op.f('uq_users_email'))
    )

    op.create_table(
        'carts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_carts_user_id_users')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_carts')),
        sa.UniqueConstraint('id', 'user_id', name=op.f('uq_carts_id_user_id')),
        sa.UniqueConstraint('user_id', name=op.f('uq_carts_user_id'))
    )

    op.create_table(
        'dishes',
        sa.Column('id', sa.String(length=5), nullable=False),
        sa.Column('restaurant_id', sa.String(length=4), nullable=False),
        sa.Column('name', sa.String(length=160), nullable=False),
        sa.Column('veg_type', sa.String(length=8), nullable=False),
        sa.Column('jain_friendly', sa.Boolean(), nullable=False),
        sa.Column('spice_level', sa.Integer(), nullable=False),
        sa.Column('allergens', sa.JSON(), nullable=False),
        sa.Column('price', sa.Integer(), nullable=False),
        sa.Column('prep_minutes', sa.Integer(), nullable=False),
        sa.Column('rating', sa.Double(), nullable=False),
        sa.CheckConstraint("NOT jain_friendly OR veg_type = 'veg'", name=op.f('ck_dishes_jain_is_veg')),
        sa.CheckConstraint("veg_type IN ('veg','egg','nonveg')", name=op.f('ck_dishes_veg_type')),
        sa.CheckConstraint('prep_minutes > 0', name=op.f('ck_dishes_positive_prep')),
        sa.CheckConstraint('price > 0', name=op.f('ck_dishes_positive_price')),
        sa.CheckConstraint('rating BETWEEN 0 AND 5', name=op.f('ck_dishes_rating')),
        sa.CheckConstraint('spice_level BETWEEN 0 AND 5', name=op.f('ck_dishes_spice_level')),
        sa.ForeignKeyConstraint(['restaurant_id'], ['restaurants.id'], name=op.f('fk_dishes_restaurant_id_restaurants')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_dishes'))
    )
    with op.batch_alter_table('dishes', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_dishes_restaurant_id'), ['restaurant_id'], unique=False)

    op.create_table(
        'user_profiles',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('address', sa.String(), nullable=True),
        sa.Column('city', sa.String(length=80), nullable=False),
        sa.Column('lat', sa.Double(), nullable=True),
        sa.Column('lng', sa.Double(), nullable=True),
        sa.Column('diet', sa.String(length=16), nullable=False),
        sa.Column('allergens', sa.JSON(), nullable=False),
        sa.Column('budget', sa.Integer(), nullable=True),
        sa.CheckConstraint("diet IN ('veg','nonveg','jain','eggetarian')", name=op.f('ck_user_profiles_diet')),
        sa.CheckConstraint('(lat IS NULL AND lng IS NULL) OR (lat IS NOT NULL AND lng IS NOT NULL AND lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180)', name=op.f('ck_user_profiles_coordinates')),
        sa.CheckConstraint('budget > 0', name=op.f('ck_user_profiles_positive_budget')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_user_profiles_user_id_users')),
        sa.PrimaryKeyConstraint('user_id', name=op.f('pk_user_profiles'))
    )

    op.create_table(
        'cart_items',
        sa.Column('cart_id', sa.Integer(), nullable=False),
        sa.Column('dish_id', sa.String(length=5), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.CheckConstraint('quantity > 0', name=op.f('ck_cart_items_positive_quantity')),
        sa.ForeignKeyConstraint(['cart_id'], ['carts.id'], name=op.f('fk_cart_items_cart_id_carts')),
        sa.ForeignKeyConstraint(['dish_id'], ['dishes.id'], name=op.f('fk_cart_items_dish_id_dishes')),
        sa.PrimaryKeyConstraint('cart_id', 'dish_id', name=op.f('pk_cart_items'))
    )

    op.create_table(
        'order_confirmations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('cart_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('cart_version', sa.Integer(), nullable=False),
        sa.Column('token_digest', sa.String(length=64), nullable=False),
        sa.Column('total', sa.Integer(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('consumed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('extra_confirmed_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint('total > 0', name=op.f('ck_order_confirmations_positive_total')),
        sa.ForeignKeyConstraint(['cart_id', 'user_id'], ['carts.id', 'carts.user_id'], name=op.f('fk_order_confirmations_cart_id_user_id_carts')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_order_confirmations')),
        sa.UniqueConstraint('id', 'user_id', name=op.f('uq_order_confirmations_id_user_id')),
        sa.UniqueConstraint('token_digest', name=op.f('uq_order_confirmations_token_digest'))
    )

    op.create_table(
        'orders',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('restaurant_id', sa.String(length=4), nullable=False),
        sa.Column('confirmation_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=24), nullable=False),
        sa.Column('delivery_address', sa.String(), nullable=False),
        sa.Column('total', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.CheckConstraint("status IN ('PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED','CANCELLED')", name=op.f('ck_orders_status')),
        sa.CheckConstraint('total > 0', name=op.f('ck_orders_positive_total')),
        sa.ForeignKeyConstraint(['confirmation_id', 'user_id'], ['order_confirmations.id', 'order_confirmations.user_id'], name=op.f('fk_orders_confirmation_id_user_id_order_confirmations')),
        sa.ForeignKeyConstraint(['restaurant_id'], ['restaurants.id'], name=op.f('fk_orders_restaurant_id_restaurants')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_orders_user_id_users')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_orders')),
        sa.UniqueConstraint('confirmation_id', name=op.f('uq_orders_confirmation_id'))
    )
    with op.batch_alter_table('orders', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_orders_user_id'), ['user_id'], unique=False)

    op.create_table(
        'order_items',
        sa.Column('order_id', sa.Integer(), nullable=False),
        sa.Column('dish_id', sa.String(length=5), nullable=False),
        sa.Column('dish_name', sa.String(), nullable=False),
        sa.Column('unit_price', sa.Integer(), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.CheckConstraint('quantity > 0', name=op.f('ck_order_items_positive_quantity')),
        sa.CheckConstraint('unit_price > 0', name=op.f('ck_order_items_positive_price')),
        sa.ForeignKeyConstraint(['dish_id'], ['dishes.id'], name=op.f('fk_order_items_dish_id_dishes')),
        sa.ForeignKeyConstraint(['order_id'], ['orders.id'], name=op.f('fk_order_items_order_id_orders')),
        sa.PrimaryKeyConstraint('order_id', 'dish_id', name=op.f('pk_order_items'))
    )


def downgrade() -> None:
    op.drop_table('order_items')
    with op.batch_alter_table('orders', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_orders_user_id'))

    op.drop_table('orders')
    op.drop_table('order_confirmations')
    op.drop_table('cart_items')
    op.drop_table('user_profiles')
    with op.batch_alter_table('dishes', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_dishes_restaurant_id'))

    op.drop_table('dishes')
    op.drop_table('carts')
    op.drop_table('users')
    with op.batch_alter_table('restaurants', schema=None) as batch_op:
        batch_op.drop_index('ix_restaurants_city_cuisine')

    op.drop_table('restaurants')
