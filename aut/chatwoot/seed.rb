# Synthetic seed data: two accounts, each with an administrator, an agent,
# an email inbox and one customer conversation. Safe to run more than once.
password = ENV.fetch('SEED_USER_PASSWORD')

def seed_user(account, role, name, email, password)
  user = User.find_by(email: email)
  unless user
    user = User.new(name: name, email: email, password: password, password_confirmation: password)
    user.skip_confirmation!
    user.save!
  end
  AccountUser.find_or_create_by!(account: account, user: user) { |link| link.role = role }
  user
end

%w[a b].each do |key|
  label = key.upcase
  support = "support@account-#{key}.example.test"
  account = Account.find_or_create_by!(name: "Account #{label}") { |a| a.support_email = support }

  seed_user(account, :administrator, "Admin #{label}", "admin.#{key}@staff.example.test", password)
  agent = seed_user(account, :agent, "Agent #{label}", "agent.#{key}.private@staff.example.test", password)

  channel = Channel::Email.find_or_create_by!(account: account, email: support)
  inbox = Inbox.find_or_create_by!(account: account, channel: channel) { |i| i.name = "Support #{label}" }
  InboxMember.find_or_create_by!(inbox: inbox, user: agent)

  next if account.conversations.exists?

  customer = "customer.#{key}@customers.example.test"
  contact_inbox = ContactInboxWithContactBuilder.new(
    source_id: customer, inbox: inbox, contact_attributes: { name: "Customer #{label}", email: customer }
  ).perform
  conversation = Conversation.create!(
    account: account, inbox: inbox, contact: contact_inbox.contact, contact_inbox: contact_inbox, assignee: agent
  )
  Message.create!(account: account, inbox: inbox, conversation: conversation, sender: contact_inbox.contact,
                  message_type: :incoming, content: "Synthetic question from customer #{label}")
end

# Skip the first-run setup page, so that the sign-in page is shown.
Redis::Alfred.delete(Redis::Alfred::CHATWOOT_INSTALLATION_ONBOARDING)

Account.order(:id).each do |account|
  roles = account.account_users.order(:id).map { |link| "#{link.role}=#{link.user.email}" }
  puts "SEEDED account=#{account.id} name=#{account.name} #{roles.join(' ')} conversations=#{account.conversations.count}"
end
