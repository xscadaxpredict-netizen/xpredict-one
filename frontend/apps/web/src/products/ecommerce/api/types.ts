export interface CheckoutLineInput {
  product_id: string;
  quantity: number;
}

export interface StoreCheckoutInput {
  items: CheckoutLineInput[];
  notes?: string;
}
